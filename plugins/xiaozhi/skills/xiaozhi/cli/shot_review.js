for (const slot of root.querySelectorAll('[data-preview]')) {
  const template = root.querySelector('template[data-image="' + slot.dataset.preview + '"]');
  slot.replaceWith(template.content.cloneNode(true));
}
for (const article of root.querySelectorAll('article')) {
  const prompt = article.querySelector('details p');
  if (!prompt) continue;
  const choices = new Map();
  for (const figure of article.querySelectorAll('figure')) {
    const name = figure.querySelector('figcaption').textContent;
    const thumb = figure.querySelector('img');
    choices.set(name, choices.has(name) || !thumb ? null : {thumb});
  }
  prompt.replaceChildren(promptFragment(prompt.textContent, choices));
}
for (const tiles of root.querySelectorAll('.tiles')) listPager(tiles)(tiles.children);

const shots = root.querySelector('.shots');
const rows = Array.from(shots.querySelectorAll('article'));
if (!rows.length) return;
const select = root.querySelector('[data-shot-select]');
const form = root.querySelector('[data-shot-jump]');
const input = form.elements.shot;
const feedback = root.querySelector('[data-feedback]');
const names = rows.map(row => row.querySelector('h4').textContent);
names.forEach((name, i) => select.add(new Option((i + 1) + ' · ' + name, String(i + 1))));

const pager = listPager(shots, 1, 1, page => {
  select.value = String(page);
  input.value = '';
  feedback.textContent = '';
});
pager(rows);
select.onchange = () => pager.goTo(Number(select.value));

function normalize(value) {
  return value.normalize('NFKC').trim().replace(/\s*[-‐‑–—]\s*/g, '-');
}
form.onsubmit = event => {
  event.preventDefault();
  const query = normalize(input.value);
  const matches = names.map((name, i) => normalize(name) === query ? i + 1 : 0).filter(Boolean);
  if (matches.length === 1) {
    pager.goTo(matches[0]);
    return;
  }
  feedback.textContent = matches.length ? '多个分镜使用此镜号，请从列表选择。' : '本集未找到该镜号，请检查后重试。';
  input.focus();
};
