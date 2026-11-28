/* app.js – Lógica del frontend del chatbot Sergio */

(function () {
  "use strict";

  // ── Estado ──────────────────────────────────────────────────────────────
  // Nuevo session_id en cada carga de página
  let sessionId = crypto.randomUUID();

  let waiting = false;
  let conversacionTerminada = false;
  let typingTimer = null;
  let typingVisible = false;
  let maxTimer = null;        // temporizador de duración máxima
  let duracionMaxMs = 0;
  let primerMensajeTs = null; // timestamp del primer mensaje del usuario

  // ── Referencias DOM ──────────────────────────────────────────────────────
  const messagesEl = document.getElementById("messages");
  const inputEl    = document.getElementById("msg-input");
  const sendBtn    = document.getElementById("send-btn");
  const typingBar  = document.getElementById("typing-bar");
  const statusEl   = document.getElementById("header-status");

  // ── Helpers ───────────────────────────────────────────────────────────────
  function now() {
    const d = new Date();
    return d.getHours().toString().padStart(2, "0") + ":" +
           d.getMinutes().toString().padStart(2, "0");
  }

  function scrollBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function addBubble(text, who) {
    const row = document.createElement("div");
    row.className = "bubble-row " + who;

    const bubble = document.createElement("div");
    bubble.className = "bubble";
    bubble.textContent = text;

    const time = document.createElement("span");
    time.className = "bubble-time";
    time.textContent = now();

    bubble.appendChild(time);
    row.appendChild(bubble);
    messagesEl.appendChild(row);
    scrollBottom();
    return row;
  }

  // ── Indicador "escribiendo…" ──────────────────────────────────────────────
  // delaySec: tiempo real de espera restante
  function startTypingIndicator(delaySec) {
    stopTypingIndicator();

    const THRESHOLD_LONG = 15;
    const start = Date.now();

    function tick() {
      const elapsed = (Date.now() - start) / 1000;
      const remaining = delaySec - elapsed;

      if (remaining <= 0) {
        stopTypingIndicator();
        return;
      }

      if (delaySec > THRESHOLD_LONG) {
        // Intermitente
        if (!typingVisible) {
          showTyping();
          const hideAfter = (3 + Math.random() * 5) * 1000;
          setTimeout(() => { if (waiting) hideTyping(); }, hideAfter);
        }
      } else {
        // Solo los últimos 2–3 s
        if (remaining <= 3) showTyping();
        else hideTyping();
      }
    }

    typingTimer = setInterval(tick, 1000);
    tick();
  }

  function showTyping() {
    typingBar.classList.add("visible");
    typingVisible = true;
    statusEl.textContent = "escribiendo…";
  }

  function hideTyping() {
    typingBar.classList.remove("visible");
    typingVisible = false;
    statusEl.textContent = "en línea";
  }

  function stopTypingIndicator() {
    if (typingTimer) { clearInterval(typingTimer); typingTimer = null; }
    hideTyping();
  }

  // ── Bloqueo de entrada ────────────────────────────────────────────────────
  function lockInput() {
    inputEl.disabled = true;
    sendBtn.disabled = true;
  }

  function unlockInput() {
    if (conversacionTerminada) return;
    inputEl.disabled = false;
    sendBtn.disabled = false;
    inputEl.focus();
  }

  // ── Revelación final ──────────────────────────────────────────────────────
  function mostrarRevelacion(textoRevelacion, textoPrivacidad) {
    conversacionTerminada = true;
    stopTypingIndicator();
    if (maxTimer) { clearTimeout(maxTimer); maxTimer = null; }
    lockInput();

    const contenido = [textoRevelacion, textoPrivacidad].filter(Boolean).join("\n\n");
    if (contenido) addBubble(contenido, "system");

    const btn = document.createElement("button");
    btn.className = "btn-nueva";
    btn.textContent = "Nueva conversación";
    messagesEl.appendChild(btn);
    scrollBottom();

    btn.addEventListener("click", () => {
      fetch("/api/nueva-sesion", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      }).finally(() => {
        sessionId = crypto.randomUUID();
        conversacionTerminada = false;
        waiting = false;
        primerMensajeTs = null;
        messagesEl.innerHTML = "";
        unlockInput();
        iniciarConversacion();
      });
    });
  }

  // ── Temporizador de duración máxima ──────────────────────────────────────
  function iniciarTemporizadorMax() {
    if (!duracionMaxMs || maxTimer) return;
    const remaining = duracionMaxMs - (Date.now() - primerMensajeTs);
    if (remaining <= 0) { onTiempoAgotado(); return; }
    maxTimer = setTimeout(onTiempoAgotado, remaining);
  }

  async function onTiempoAgotado() {
    maxTimer = null;
    if (waiting || conversacionTerminada) return;
    lockInput();
    waiting = true;
    startTypingIndicator(5);

    try {
      const res = await fetch("/api/tiempo-agotado", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });
      const data = await res.json();
      const espera = (data.espera_restante_seg || 5) * 1000;
      await sleep(espera);
      stopTypingIndicator();
      waiting = false;
      addBubble(data.texto, "sergio");
      unlockInput(); // usuario responde la pregunta final
    } catch (_) {
      stopTypingIndicator();
      waiting = false;
      unlockInput();
    }
  }

  // ── Envío de mensajes ─────────────────────────────────────────────────────
  async function sendMessageWithIndicator() {
    if (waiting || conversacionTerminada) return;
    const text = inputEl.value.trim();
    if (!text) return;

    inputEl.value = "";
    inputEl.style.height = "auto";
    addBubble(text, "user");

    // Registra primer mensaje del usuario para el temporizador
    if (!primerMensajeTs) {
      primerMensajeTs = Date.now();
      iniciarTemporizadorMax();
    }

    lockInput();
    waiting = true;
    // Muestra indicador mientras espera respuesta del servidor
    // (aún no sabemos el delay real; usamos heurística inicial)
    startTypingIndicator(10);

    try {
      const res = await fetch("/api/mensaje", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, texto: text }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        stopTypingIndicator();
        waiting = false;
        unlockInput();
        return;
      }

      const data = await res.json();

      if (data.tipo === "revelacion") {
        // Sin espera extra
        stopTypingIndicator();
        waiting = false;
        mostrarRevelacion(data.texto_revelacion, data.texto_privacidad);
        return;
      }

      if (data.tipo === "respuesta") {
        const espera = (data.espera_restante_seg || 0) * 1000;

        // Ajusta el indicador al tiempo restante real
        stopTypingIndicator();
        if (espera > 100) startTypingIndicator(data.espera_restante_seg);

        await sleep(espera);
        stopTypingIndicator();
        waiting = false;
        addBubble(data.texto, "sergio");

        if (data.fase === "terminada") {
          // Excepción de seguridad: mostrar revelación inmediatamente
          mostrarRevelacion(
            "Esta fue una prueba. Puedes terminarla cuando quieras.",
            ""
          );
          return;
        }

        unlockInput();
      }
    } catch (_) {
      stopTypingIndicator();
      waiting = false;
      unlockInput();
    }
  }

  // ── Inicio de conversación ────────────────────────────────────────────────
  async function iniciarConversacion() {
    lockInput();
    waiting = true;
    startTypingIndicator(5);

    try {
      const res = await fetch("/api/mensaje-inicial", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });

      if (!res.ok) { stopTypingIndicator(); waiting = false; unlockInput(); return; }

      const data = await res.json();
      duracionMaxMs = (data.duracion_max_seg || 300) * 1000;

      const delay = (data.delay || 5) * 1000;
      stopTypingIndicator();
      startTypingIndicator(data.delay || 5);
      await sleep(delay);
      stopTypingIndicator();
      addBubble(data.texto, "sergio");
    } catch (_) {
      stopTypingIndicator();
    }
    waiting = false;
    unlockInput();
  }

  function sleep(ms) {
    return new Promise(r => setTimeout(r, ms));
  }

  // ── Eventos ───────────────────────────────────────────────────────────────
  sendBtn.addEventListener("click", sendMessageWithIndicator);

  inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessageWithIndicator();
    }
  });

  inputEl.addEventListener("input", () => {
    inputEl.style.height = "auto";
    inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + "px";
  });

  // ── Arranque ──────────────────────────────────────────────────────────────
  iniciarConversacion();
})();
