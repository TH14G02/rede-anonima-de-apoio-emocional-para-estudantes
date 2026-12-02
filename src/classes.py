"""Modelos simples do domínio Sekhmet.

A aplicação web mantém as sessões ativas em memória no módulo session_manager.
Estas classes podem ser usadas em testes ou em futuras extensões do projeto.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

Role = Literal["estudante", "ouvinte"]


@dataclass(slots=True)
class Usuario:
    tipo: Role
    id: str = field(default_factory=lambda: uuid4().hex)
    avaliacao: int | None = None
    foto_perfil: str = "/static/images/gato-avatar.webp"

    def avaliar(self, nota: int) -> None:
        if not 1 <= nota <= 5:
            raise ValueError("A avaliação deve estar entre 1 e 5.")
        self.avaliacao = nota


@dataclass(slots=True)
class Estudante(Usuario):
    tipo: Role = "estudante"


@dataclass(slots=True)
class Ouvinte(Usuario):
    tipo: Role = "ouvinte"
    observacoes: list[str] = field(default_factory=list)

    def fazer_observacao(self, mensagem: str) -> None:
        texto = mensagem.strip()
        if texto:
            self.observacoes.append(texto)


@dataclass(slots=True)
class Conversa:
    estudante: Estudante
    ouvinte: Ouvinte
    id: str = field(default_factory=lambda: uuid4().hex)
    historico: list[dict[str, str]] = field(default_factory=list)

    def receber_mensagem(self, mensagem: str, usuario: Usuario) -> None:
        texto = mensagem.strip()
        if not texto:
            raise ValueError("A mensagem não pode estar vazia.")
        if usuario.id not in {self.estudante.id, self.ouvinte.id}:
            raise ValueError("O usuário não participa desta conversa.")
        self.historico.append(
            {
                "data": datetime.now(timezone.utc).isoformat(),
                "mensagem": texto,
                "usuario": usuario.tipo,
            }
        )

    def apagar_historico(self) -> None:
        self.historico.clear()
