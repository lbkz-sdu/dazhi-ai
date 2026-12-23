// Keep page changes local to this list, including when multiple cards share a document.
function listPager(container, initialPage = 1, pageSize = 5, onPageChange) {
  const controls = document.createElement('div');
  controls.setAttribute('role', 'group');
  controls.setAttribute('aria-label', '列表分页');
  const previous = document.createElement('button');
  const next = document.createElement('button');
  const label = document.createElement('span');
  previous.className = next.className = 'btn';
  previous.type = next.type = 'button';
  previous.textContent = '上一页';
  next.textContent = '下一页';
  label.setAttribute('aria-live', 'polite');
  controls.append(label, previous, next);
  container.after(controls);
  let page = initialPage;
  let rows = [];
  function render() {
    const pages = Math.ceil(rows.length / pageSize);
    page = Math.max(1, Math.min(page, pages));
    rows.forEach((row, i) => { row.hidden = Math.floor(i / pageSize) + 1 !== page; });
    controls.hidden = pages <= 1;
    if (onPageChange) onPageChange(page);
    label.textContent = ' 第 ' + page + ' / ' + pages + ' 页 ';
    previous.disabled = page <= 1;
    next.disabled = page >= pages;
  }
  previous.onclick = () => { page--; render(); };
  next.onclick = () => { page++; render(); };
  const update = (items, reset = false) => {
    rows = Array.from(items);
    if (reset) page = 1;
    render();
  };
  update.goTo = target => {
    page = target;
    render();
  };
  return update;
}
