let top_games = new Map();

function reconcileTopGames(data) {
    const now = performance.now();

    const topGames = [...data]
        .sort((a, b) => b.duration - a.duration)
        .slice(0, 3);

    const newTopGames = new Map();

    topGames.forEach(game => {
        newTopGames.set(game.name, {
            name: game.name,
            duration: game.duration,
            isActiveWindow: game.is_active_window,
            reconciledAt: now
        });
    });

    top_games = newTopGames;
}

function renderTopGames() {
    const container = document.querySelector("#top-games");
    container.innerHTML = "";

    for (const game of top_games.values()) {
        const elapsed =
            (performance.now() - game.reconciledAt) / 1000;

        const displayedDuration =
            game.duration +
            (game.isActiveWindow ? elapsed : 0);

        const card = document.createElement("div");
        card.className = "top-game-card";

        card.innerHTML = `
            <div class="top-game-name">${game.name}</div>
            <div class="top-game-duration">
                ${formatDuration(displayedDuration)}
            </div>
        `;

        container.append(card);
    }
}

async function renderTopGamesLoop(today_data) {

    reconcileTopGames(today_data);
    renderTopGames();

    // Update displayed timers every second
    setInterval(() => {
        renderTopGames();
    }, 1000);

    // Reconcile with backend every 30 seconds
    setInterval(async () => {
        const today_data = await get_today_sessions();

        reconcileTopGames(today_data);
        renderTopGames();
    }, 30_000);
}