//EGGS

const filterButtons = document.querySelectorAll(".filter-buttons button");
const cards = document.querySelectorAll(".card");

filterButtons.forEach(button => button.addEventListener("click", () => filterCards(button)));

function filterCards(button) {
  const tag = button.dataset.tag.toLowerCase();
  let shown = 0;

  filterButtons.forEach(btn => {
    btn.classList.toggle("active", btn === button);
    btn.setAttribute("aria-pressed", btn === button);
  });
  cards.forEach(card => {
    const match = tag === "all" || card.dataset.tags.split(" ").includes(tag);
    card.classList.toggle("hidden", !match);
    if (match) shown++;
  });
  document.getElementById("count").textContent = shown === 1 ? "1 project" : `${shown} projects`;
}
filterCards(filterButtons[0]);

cards.forEach(card => {
  const egg = card.querySelector(".egg");
  egg.addEventListener("click", () => egg.setAttribute("aria-expanded", card.classList.toggle("open")));
});

document.getElementById("portfolio-card").addEventListener("click", e => {
  e.preventDefault();
  e.target.previousElementSibling.textContent = "Psst… You're already here! This is the portfolio.";
  e.target.textContent = "Oh right, carry on";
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

document.querySelectorAll(".goal:not(.done)").forEach(goal => {
  goal.querySelector("input").addEventListener("click", async e => {
    e.preventDefault(); // only Alex gets to check these off
    goal.classList.remove("shake");
    void goal.offsetWidth; // restart the animation
    goal.classList.add("shake");
    const waiting = nextReply;
    nextReply = waiting.then(fetchReply);
    const [reply] = await waiting;
    document.querySelectorAll(".reply").forEach(p => { p.textContent = ""; });
    goal.querySelector(".reply").textContent = reply;
  });
});
