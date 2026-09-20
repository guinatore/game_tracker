let current_sessions = new Map();



function reconcileSessions(data) {
    const now = performance.now();

    const newSessions = new Map();

    data
        .sort((a, b) =>
            b.activity_duration_seconds - a.activity_duration_seconds
        )
        .forEach(session => {
            newSessions.set(session.name, {
                name: session.name,
                openSinceSeconds: session.open_since_seconds,
                activitySeconds: session.activity_duration_seconds,
                isActiveWindow: session.is_active_window,
                reconciledAt: now
            });
        });

    current_sessions = newSessions;
}

function renderSessions() {
    const container = document.querySelector("#ongoing-sessions");

    container.innerHTML = "";

    for (const session of current_sessions.values()) {
        const elapsed =
            (performance.now() - session.reconciledAt) / 1000;


        const activity =
            session.activitySeconds + (session.isActiveWindow ? elapsed : 0);

        const open_since =
            session.openSinceSeconds + elapsed;

        const card = document.createElement("div");

        card.className = "session-card";
        if (session.isActiveWindow) {
            card.classList.add("active-window");
        }

        card.innerHTML = `
            <div class="session-name">${session.name}</div>
            <div class="session-active">
                ${formatDuration(activity)}
            </div>
            <div class="session-opened">
                Open since ${formatDuration(open_since)}
            </div>
        `;

        container.append(card);
    }
}

async function renderOngoingSessionsLoop() {
    // Initial synchronization
    const current_session_data = await get_current_sessions();
    reconcileSessions(current_session_data);
    renderSessions();

    // Keep the displayed timer ticking
    setInterval(() => {
        renderSessions();
    }, 1000);

    // Reconcile with backend
    setInterval(async () => {
        const current_session_data = await get_current_sessions();
        reconcileSessions(current_session_data);
        renderSessions();
    }, 30_000);
}