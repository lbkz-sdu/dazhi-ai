// Keep page changes local to this list, including when multiple cards share a document.
function listPager(container, initialPage = 1, pageSize = 5, onPageChange) {
  const controls = document.createElement('div');
  controls.setAttribute('role', 'group');
  controls.setAttribute('aria-label', '列表分页');
  const previous = document.createElement('button');
  const next = document.createElement('button');
  const label = document.createElement('span');
  previous.type = next.type = 'button';
  previous.textContent = '上一页';
  next.textContent = '下一页';
  label.setAttribute('aria-live', 'polite');
  Object.assign(controls.style, {
    justifyContent: 'flex-end', alignItems: 'center', flexWrap: 'wrap',
    gap: '8px', paddingBlock: '10px', width: '100%', boxSizing: 'border-box'
  });
  for (const button of [previous, next]) {
    Object.assign(button.style, {
      font: 'inherit', padding: '4px 10px', borderRadius: '6px',
      border: '1px solid #8886', background: 'transparent', color: 'inherit'
    });
  }
  controls.append(label, previous, next);
  container.after(controls);
  let page = initialPage;
  let rows = [];
  function render() {
    const pages = Math.ceil(rows.length / pageSize);
    page = Math.max(1, Math.min(page, pages));
    rows.forEach((row, i) => { row.hidden = Math.floor(i / pageSize) + 1 !== page; });
    controls.hidden = pages <= 1;
    controls.style.display = controls.hidden ? 'none' : 'flex';
    if (onPageChange) onPageChange(page);
    label.textContent = ' 第 ' + page + ' / ' + pages + ' 页 ';
    previous.disabled = page <= 1;
    next.disabled = page >= pages;
    for (const button of [previous, next]) {
      button.style.opacity = button.disabled ? '.4' : '1';
      button.style.cursor = button.disabled ? 'default' : 'pointer';
    }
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
