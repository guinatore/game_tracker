"use strict";

async function get_current_sessions() {

    const res = await fetch(`${API_URL}/ongoing`, {
        method: "GET",
        headers: { "Content-Type": "application/json" }
    })

    return await res.json();

}

async function get_today_sessions() {

    const res = await fetch(`${API_URL}/today`, {
        method: "GET",
        headers: { "Content-Type": "application/json" }
    })

    return await res.json();

}

function renderTodayChart(today_data) {

    const width = 700;
    const height = 500;

    const radius = 240;

    const chartCenterX = 250;
    const chartCenterY = height / 2;

    // Create SVG
    const svg = d3
        .create("svg")
        .attr("width", width)
        .attr("height", height)
        .attr("viewBox", `0 0 ${width} ${height}`);

    // Create chart group
    const chart = svg
        .append("g")
        .attr("transform", `translate(${chartCenterX}, ${chartCenterY})`);

    // Pie layout
    const pie = d3
        .pie()
        .value(d => d.duration);

    // Arc generator
    const arc = d3
        .arc()
        .innerRadius(0)
        .outerRadius(radius);

    // Colors
    const color = d3
        .scaleOrdinal()
        .domain(today_data.map(d => d.name))
        .range(d3.schemeTableau10);

    // Draw pie slices
    const arcs = chart
        .selectAll("path")
        .data(pie(today_data))
        .join("path")
        .attr("d", arc)
        .attr("fill", d => color(d.data.name))
        .attr("stroke", "white")
        .attr("stroke-width", 2);

    // Tooltip
    const tooltip = d3
        .select("body")
        .append("div")
        .style("position", "absolute")
        .style("visibility", "hidden")
        .style("background", "white")
        .style("border", "1px solid #ccc")
        .style("padding", "8px")
        .style("border-radius", "4px")
        .style("pointer-events", "none");

    arcs
        .on("mouseover", function (event, d) {
            tooltip
                .style("visibility", "visible")
                .html(`
                <strong>${d.data.name}</strong><br>
                ${(d.data.duration / 3600).toFixed(2)} hours
            `);
        })
        .on("mousemove", function (event) {
            tooltip
                .style("left", `${event.pageX + 10}px`)
                .style("top", `${event.pageY + 10}px`);
        })
        .on("mouseout", function () {
            tooltip.style("visibility", "hidden");
        });

    // Legend
    const legend = svg
        .append("g")
        .attr(
            "transform",
            `translate(${chartCenterX + radius + 30}, 100)`
        );

    const legendItems = legend
        .selectAll("g")
        .data(today_data)
        .join("g")
        .attr("transform", (d, i) => `translate(0, ${i * 25})`);

    // Legend color square
    legendItems
        .append("rect")
        .attr("width", 15)
        .attr("height", 15)
        .attr("fill", d => color(d.name));

    // Legend text
    legendItems
        .append("text")
        .attr("x", 22)
        .attr("y", 12)
        .text(d => d.name);

    // Add SVG to page
    document.getElementById("session-chart").appendChild(svg.node())

}



async function init() {

    renderOngoingSessionsLoop();

    const today_data = await get_today_sessions()

    renderTodayChart(today_data)

    renderTopGamesLoop(today_data)
}

init()