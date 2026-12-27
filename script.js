//CARDS


const filterButtons = document.querySelectorAll(".filter-buttons button");
const cards = document.querySelectorAll(".card");

filterButtons.forEach(button => {
  button.addEventListener("click", e => {
    filterCards(e.currentTarget);
  });
});

function filterCards(button) {
  const tag = button.dataset.tag.toLowerCase();

  filterButtons.forEach(btn => {
    btn.classList.toggle("active", btn === button);
    btn.setAttribute("aria-pressed", btn === button);
  });

  // Tags are written in mixed case, so compare them in lower case
  cards.forEach(card => {
    const cardTags = card.dataset.tags.toLowerCase().trim().split(/\s+/);
    card.classList.toggle("hidden", tag !== "all" && !cardTags.includes(tag));
  });
}

const allButton = document.querySelector('.filter-buttons [data-tag="all"]');
if (allButton) filterCards(allButton);


//POPUPS

const popup = document.getElementById("popup");

function showPopup(message, buttonText, shake) {
  popup.querySelector("p").textContent = message;
  popup.querySelector("button").textContent = buttonText;
  popup.showModal();
  if (shake) shakeIt(popup);
}

// Clicking outside the popup closes it
popup.addEventListener("click", e => {
  if (e.target !== popup) return;
  const box = popup.getBoundingClientRect();
  const inside = e.clientX >= box.left && e.clientX <= box.right && e.clientY >= box.top && e.clientY <= box.bottom;
  if (!inside) popup.close();
});

function shakeIt(el) {
  el.classList.remove("shake");
  void el.offsetWidth; // restart the animation
  el.classList.add("shake");
}

document.getElementById("portfolio-card").addEventListener("click", e => {
  e.preventDefault();
  showPopup("Psst… You're already here! This is the portfolio.", "Oh right, carry on");
});


//GOALS

const deckSize = 18;
let deck = [];
let nextReply = fetchReply();

// Deals from a shuffled deck, so nothing repeats until every reply has been used
function fetchReply() {
  if (!deck.length) {
    deck = [...Array(deckSize).keys()];
    for (let i = deck.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [deck[i], deck[j]] = [deck[j], deck[i]];
    }
  }
  const id = deck.pop();
  return fetch(`q/${id}.bin`)
    .then(response => {
      if (!response.ok) throw new Error(response.status);
      return response.arrayBuffer();
    })
    .then(buffer => {
      let x = (id * 7919 + 104729) >>> 0;
      const bytes = new Uint8Array(buffer).map(byte => {
        x = (Math.imul(x, 1664525) + 1013904223) >>> 0;
        return byte ^ (x >>> 24);
      });
      return new TextDecoder().decode(bytes).split("|");
    })
    .catch(() => ["Nope.", "OK"]);
}

document.querySelectorAll(".goal:not(.done) input").forEach(box => {
  box.addEventListener("click", async e => {
    e.preventDefault(); // only Alex gets to check these off
    shakeIt(box.closest("label"));
    const reply = await nextReply;
    if (popup.open) return;
    nextReply = fetchReply();
    showPopup(...reply, true);
  });
});


//TRAILS

// Draws a dotted path through a list of stops, and redraws it when they move
function drawTrail(list, stopSelector, along) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("class", "route");
  svg.setAttribute("aria-hidden", "true");
  svg.append(path);
  list.parentNode.insertBefore(svg, list);

  function draw() {
    const base = svg.getBoundingClientRect();
    const points = [...list.querySelectorAll(stopSelector)].map(stop => {
      const box = stop.getBoundingClientRect();
      return [box.left + box.width / 2 - base.left, (along === "foot" ? box.bottom : box.top + box.height / 2) - base.top];
    });
    path.setAttribute("d", points.map(([x, y], i) => {
      if (i === 0) return `M${x} ${y}`;
      const [px, py] = points[i - 1];
      const bend = (y - py) / 2;
      return along === "foot"
        ? `C${px} ${py + bend} ${x} ${y - bend} ${x} ${y}`
        : `Q${(px + x) / 2 + bend * 0.35} ${(py + y) / 2 - (x - px) * 0.12} ${x} ${y}`;
    }).join(" "));
  }
  new ResizeObserver(draw).observe(list);
  document.fonts?.ready.then(draw);
  list.addEventListener("toggle", draw, true);
  draw();
}

drawTrail(document.querySelector(".trail"), ".marker", "foot");
drawTrail(document.querySelector(".map ol"), ".goal", "middle");
