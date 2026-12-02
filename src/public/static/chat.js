const params = new URLSearchParams(window.location.search);
let sessionId = params.get("session") || sessionStorage.getItem("sekhmet_session");
let currentRole = null;
let peerRole = null;
let socket = null;
let selectedRating = null;
let reconnectAttempts = 0;
let ended = false;

const $ = (id) => document.getElementById(id);
const roleNames = { estudante: "Estudante", ouvinte: "Ouvinte" };
const roleIcons = { estudante: "♧", ouvinte: "♡" };

const elements = {
  currentRole: $("current-role"), roleSymbol: $("role-symbol"), pairBar: $("pair-bar"),
  pairIndicator: $("pair-indicator"), pairTitle: $("pair-title"), pairDescription: $("pair-description"),
  rematch: $("rematch-button"), messages: $("messages-panel"), empty: $("empty-chat"),
  emptyTitle: $("empty-title"), emptyDescription: $("empty-description"), form: $("message-form"),
  input: $("message-input"), send: $("send-button"), feedback: $("chat-feedback"),
  end: $("end-button"), risk: $("risk-banner"), rating: $("rating-panel"),
  finished: $("finished-panel"), ratingSubmit: $("rating-submit"), skipRating: $("skip-rating"),
};

function setFeedback(message, kind = "") {
  elements.feedback.textContent = message;
  elements.feedback.className = `chat-feedback ${kind}`.trim();
}

function setWaiting() {
  peerRole = null;
  elements.pairBar.dataset.state = "waiting";
  elements.pairIndicator.textContent = "…";
  elements.pairTitle.textContent = "Procurando um par...";
  elements.pairDescription.textContent = "Assim que alguém estiver disponível, a conversa começa.";
  elements.rematch.hidden = true;
  elements.input.disabled = true;
  elements.send.disabled = true;
  elements.end.hidden = true;
  elements.empty.hidden = false;
  elements.emptyTitle.textContent = "Aguardando conexão...";
  elements.emptyDescription.textContent = "Você verá as mensagens aqui quando seu par estiver disponível.";
}

function setPaired(otherRole) {
  peerRole = otherRole || (currentRole === "estudante" ? "ouvinte" : "estudante");
  elements.pairBar.dataset.state = "paired";
  elements.pairIndicator.textContent = "✓";
  elements.pairTitle.textContent = `Pareado com: ${roleNames[peerRole] || "Seu par"}`;
  elements.pairDescription.textContent = "Sua conversa está pronta. Comece quando se sentir à vontade.";
  elements.rematch.hidden = false;
  elements.input.disabled = false;
  elements.send.disabled = false;
  elements.end.hidden = false;
  elements.empty.hidden = elements.messages.querySelectorAll(".message-row").length > 0;
  elements.emptyTitle.textContent = "Sua conversa aparecerá aqui...";
  elements.emptyDescription.textContent = "Envie uma mensagem para começar!";
  elements.input.focus();
}

function addMessage(message) {
  elements.empty.hidden = true;
  const isMine = message.sender_id === sessionId;
  const row = document.createElement("article");
  row.className = `message-row ${isMine ? "mine" : "theirs"}`;

  const avatar = document.createElement("img");
  avatar.className = "message-avatar";
  const avatarRole = message.role === "estudante" ? "estudante" : "ouvinte";
  avatar.src = `/static/images/fotos-perfil/${avatarRole}/gato.webp`;
  avatar.alt = "Avatar de gato";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  const author = document.createElement("strong");
  author.textContent = isMine ? "Você" : (roleNames[message.role] || "Seu par");
  const time = document.createElement("time");
  const date = new Date(message.sent_at);
  time.textContent = Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  meta.append(author, time);
  const content = document.createElement("p");
  content.textContent = message.content;
  bubble.append(meta, content);
  if (isMine) row.append(bubble, avatar);
  else row.append(avatar, bubble);
  elements.messages.append(row);
  elements.messages.scrollTop = elements.messages.scrollHeight;
}

function showRiskAlert(data) {
  $("risk-title").textContent = data.title || "Você merece apoio agora.";
  $("risk-message").textContent = data.message || "Procure alguém de confiança e apoio profissional.";
  elements.risk.hidden = false;
  elements.risk.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function handleEvent(event) {
  switch (event.type) {
    case "state":
      if (event.state === "paired") setPaired(event.peer_role);
      else if (event.state === "waiting") setWaiting();
      else showFinished(false);
      break;
    case "waiting":
      setWaiting();
      if (event.message) setFeedback(event.message, "info");
      break;
    case "matched":
      setFeedback("Seu par está disponível. A conversa está aberta.", "success");
      setPaired(event.peer_role);
      break;
    case "chat_message":
      addMessage(event.message);
      break;
    case "blocked":
      setFeedback(event.message || "Essa mensagem não foi enviada. Tente reformular com respeito.", "warning");
      break;
    case "risk_alert":
      showRiskAlert(event);
      break;
    case "ended":
      showFinished(true);
      break;
    case "error":
      setFeedback(event.message || "Não foi possível processar a mensagem.", "warning");
      break;
  }
}

function connectSocket() {
  if (!sessionId || ended) return;
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  const activeSocket = new WebSocket(`${protocol}//${window.location.host}/ws/${encodeURIComponent(sessionId)}`);
  socket = activeSocket;
  activeSocket.addEventListener("open", () => {
    reconnectAttempts = 0;
    setFeedback("Conectado ao Sekhmet.", "success");
  });
  activeSocket.addEventListener("message", (event) => {
    try { handleEvent(JSON.parse(event.data)); }
    catch { setFeedback("Recebemos uma atualização que não pôde ser interpretada.", "warning"); }
  });
  activeSocket.addEventListener("close", () => {
    if (ended || socket !== activeSocket) return;
    reconnectAttempts += 1;
    if (reconnectAttempts <= 5) {
      setFeedback("Conexão interrompida. Tentando reconectar...", "warning");
      window.setTimeout(connectSocket, Math.min(1000 * reconnectAttempts, 5000));
    } else {
      setFeedback("Não foi possível reconectar. Atualize a página para tentar novamente.", "warning");
    }
  });
  activeSocket.addEventListener("error", () => {
    if (socket === activeSocket) setFeedback("Não foi possível estabelecer a conexão com o chat.", "warning");
  });
}

async function loadSession() {
  if (!sessionId) {
    window.location.replace("/");
    return;
  }
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Sessão não encontrada.");
    currentRole = data.role;
    elements.currentRole.textContent = roleNames[currentRole] || "Participante";
    elements.roleSymbol.textContent = roleIcons[currentRole] || "♡";
    if (data.state === "paired") setPaired(data.peer_role);
    else if (data.state === "waiting") setWaiting();
    else showFinished(false);
    connectSocket();
  } catch (error) {
    setFeedback(error.message || "Não foi possível carregar a sessão.", "warning");
    window.setTimeout(() => window.location.replace("/"), 1800);
  }
}

function showFinished(allowRating) {
  ended = true;
  elements.input.disabled = true;
  elements.send.disabled = true;
  elements.end.hidden = true;
  elements.rematch.hidden = true;
  elements.pairBar.dataset.state = "ended";
  elements.pairIndicator.textContent = "✓";
  elements.pairTitle.textContent = "Conversa encerrada";
  elements.pairDescription.textContent = "O histórico temporário foi apagado.";
  elements.rating.hidden = !allowRating;
  elements.finished.hidden = allowRating;
  elements.empty.hidden = true;
  if (socket && socket.readyState === WebSocket.OPEN) socket.close();
}

async function finishConversation(rating = null) {
  if (!sessionId) return;
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/end`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating }),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || "Não foi possível encerrar a conversa.");
    }
    showFinished(false);
    elements.finished.hidden = false;
    elements.finished.querySelector("strong").textContent = "Obrigado por participar.";
  } catch (error) {
    setFeedback(error.message, "warning");
  }
}

elements.form.addEventListener("submit", (event) => {
  event.preventDefault();
  const content = elements.input.value.trim();
  if (!content || !socket || socket.readyState !== WebSocket.OPEN) {
    setFeedback("Aguarde a conexão com seu par antes de enviar.", "warning");
    return;
  }
  socket.send(JSON.stringify({ type: "message", content }));
  elements.input.value = "";
  elements.input.focus();
});

elements.rematch.addEventListener("click", async () => {
  elements.rematch.disabled = true;
  setFeedback("Procurando outra pessoa para conversar...", "info");
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/rematch`, { method: "POST" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Não foi possível trocar de par.");
    if (socket) socket.close();
    sessionId = data.id;
    sessionStorage.setItem("sekhmet_session", sessionId);
    window.history.replaceState({}, "", `/chat?session=${encodeURIComponent(sessionId)}`);
    elements.messages.querySelectorAll(".message-row").forEach((node) => node.remove());
    elements.risk.hidden = true;
    setWaiting();
    if (data.state === "paired") setPaired(data.peer_role);
    ended = false;
    connectSocket();
  } catch (error) {
    setFeedback(error.message, "warning");
  } finally {
    elements.rematch.disabled = false;
  }
});

elements.end.addEventListener("click", () => {
  elements.rating.hidden = false;
  elements.rating.scrollIntoView({ behavior: "smooth", block: "nearest" });
});

document.querySelectorAll("[data-rating]").forEach((button) => {
  button.addEventListener("click", () => {
    selectedRating = Number(button.dataset.rating);
    document.querySelectorAll("[data-rating]").forEach((star) => {
      star.classList.toggle("selected", Number(star.dataset.rating) <= selectedRating);
      star.setAttribute("aria-pressed", Number(star.dataset.rating) === selectedRating ? "true" : "false");
    });
    elements.ratingSubmit.disabled = false;
  });
});

elements.ratingSubmit.addEventListener("click", () => finishConversation(selectedRating));
elements.skipRating.addEventListener("click", () => finishConversation(null));
$("risk-dismiss").addEventListener("click", () => { elements.risk.hidden = true; });

loadSession();
