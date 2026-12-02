const roleButtons = document.querySelectorAll("[data-role]");
const statusLine = document.getElementById("home-status");

async function startSession(role) {
  statusLine.textContent = "Preparando seu espaço de conversa...";
  roleButtons.forEach((button) => { button.disabled = true; });

  try {
    const response = await fetch("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Não foi possível iniciar a sessão.");

    sessionStorage.setItem("sekhmet_session", data.id);
    window.location.href = `/chat?session=${encodeURIComponent(data.id)}`;
  } catch (error) {
    statusLine.textContent = error.message || "Ocorreu um erro. Tente novamente.";
    roleButtons.forEach((button) => { button.disabled = false; });
  }
}

roleButtons.forEach((button) => {
  button.addEventListener("click", () => startSession(button.dataset.role));
});
