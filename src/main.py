from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.rede_de_apoio.moderation import moderate_message
from src.rede_de_apoio.session_manager import Role, manager

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "public" / "static"
load_dotenv(BASE_DIR.parent / ".env")


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    # Os históricos são mantidos somente em memória e desaparecem ao parar o processo.


app = FastAPI(
    title="Sekhmet — Rede de Apoio",
    description="Protótipo de chat anônimo de acolhimento entre estudantes.",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class CreateSessionRequest(BaseModel):
    role: Literal["estudante", "ouvinte"]


class EndSessionRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)


class MessageRequest(BaseModel):
    type: Literal["message"]
    content: str = Field(min_length=1, max_length=700)


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    return FileResponse(TEMPLATES_DIR / "index.html")


@app.get("/chat", include_in_schema=False)
async def chat_page() -> FileResponse:
    return FileResponse(TEMPLATES_DIR / "chat.html")


@app.get("/comunidade", include_in_schema=False)
async def community_page() -> FileResponse:
    return FileResponse(TEMPLATES_DIR / "comunidade.html")


@app.get("/sobre", include_in_schema=False)
async def about_page() -> FileResponse:
    return FileResponse(TEMPLATES_DIR / "sobre.html")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": "Sekhmet"}


@app.post("/api/sessions", status_code=201)
async def create_session(payload: CreateSessionRequest) -> dict:
    session = await manager.create_session(payload.role)
    status = await manager.get_status(session.id)
    return {
        **(status or {}),
        "avatar": f"/static/images/fotos-perfil/{session.role}/gato.webp",
        "message": "Sessão anônima criada. Nenhum dado pessoal é solicitado.",
    }


@app.get("/api/sessions/{session_id}")
async def session_status(session_id: str) -> dict:
    status = await manager.get_status(session_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Sessão não encontrada. Inicie uma nova sessão.")
    return status


@app.post("/api/sessions/{session_id}/rematch", status_code=201)
async def rematch(session_id: str) -> dict:
    session = await manager.rematch(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sessão não encontrada. Inicie uma nova sessão.")
    status = await manager.get_status(session.id)
    return {**(status or {}), "avatar": f"/static/images/fotos-perfil/{session.role}/gato.webp"}


@app.post("/api/sessions/{session_id}/end")
async def end_session(session_id: str, payload: EndSessionRequest) -> dict:
    participants = await manager.end_session(session_id, payload.rating)
    if not participants:
        raise HTTPException(status_code=404, detail="Sessão não encontrada.")
    for participant in participants:
        if participant.id == session_id:
            continue
        try:
            if participant.websocket:
                await participant.websocket.send_json({"type": "ended", "reason": "A conversa foi encerrada. O histórico foi apagado."})
        except Exception:
            pass
    return {"status": "ended", "history_deleted": True}


@app.get("/api/ratings")
async def ratings() -> dict:
    # Apenas estatísticas agregadas; a nota não fica associada ao identificador temporário.
    return manager.rating_summary()


@app.websocket("/ws/{session_id}")
async def chat_socket(websocket: WebSocket, session_id: str) -> None:
    session = await manager.get_session(session_id)
    if session is None:
        await websocket.close(code=4404, reason="Sessão não encontrada")
        return

    await websocket.accept()
    await manager.attach_websocket(session_id, websocket)
    status = await manager.get_status(session_id)
    if status:
        await websocket.send_json({"type": "state", **status})
        if status["state"] == "paired":
            await websocket.send_json({"type": "matched", "peer_role": status["peer_role"]})
        elif status["state"] == "waiting":
            await websocket.send_json({"type": "waiting"})
        else:
            await websocket.send_json({"type": "ended"})

    try:
        while True:
            incoming = await websocket.receive_json()
            try:
                payload = MessageRequest.model_validate(incoming)
            except Exception:
                await websocket.send_json({"type": "error", "message": "Não foi possível ler essa mensagem."})
                continue

            content = payload.content.strip()
            if not content:
                continue
            result = await moderate_message(content)

            if result.blocked:
                if result.risk:
                    await websocket.send_json({
                        "type": "risk_alert",
                        "title": "Você merece apoio agora",
                        "message": "Se estiver passando por uma situação difícil, procure um adulto de confiança e apoio profissional. O CVV oferece atendimento gratuito, 24 horas.",
                        "phone": "188",
                        "url": "https://cvv.org.br",
                    })
                await websocket.send_json({"type": "blocked", "message": result.reason})
                continue

            message, participants = await manager.add_message(session_id, content)
            if message is None:
                await websocket.send_json({"type": "waiting", "message": "Aguarde seu par para iniciar a conversa."})
                continue

            if result.risk:
                alert = {
                    "type": "risk_alert",
                    "title": "Você merece apoio agora",
                    "message": "Se estiver passando por uma situação difícil, procure um adulto de confiança e apoio profissional. O CVV oferece atendimento gratuito, 24 horas.",
                    "phone": "188",
                    "url": "https://cvv.org.br",
                }
                for participant in participants:
                    await manager.notify(participant, alert)

            for participant in participants:
                await manager.notify(participant, {"type": "chat_message", "message": message})
    except WebSocketDisconnect:
        await manager.disconnect_session(session_id, websocket)
    except Exception:
        await manager.disconnect_session(session_id, websocket)
        try:
            await websocket.close(code=1011)
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("src.main:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")), reload=True)
