// Inline, card-scoped subset of Studio. The host may mount several independent cards.
((root) => {
  const icons = {
    角色:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
    场景:'M3 19 9 7l4 7 3-5 5 10H3ZM18 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
    道具:'M12 2 3 7v10l9 5 9-5V7l-9-5ZM3 7l9 5 9-5m-9 5v10M8 4l9 5',
  };
  function icon(key) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    const path = document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d',icons[key]);
    svg.append(path);
    return svg;
  }
  const header = root.querySelector('.topbar,.login-card header');
  if (header) {
    const brand = document.createElement('span');
    brand.className = 'brand';
    const mark = document.createElement('span');
    mark.className = 'brand-mark';
    mark.setAttribute('aria-hidden','true');
    mark.textContent = '小';
    const title = document.createElement('span');
    title.className = 'brand-title';
    title.textContent = '小吱工作室';
    brand.append(mark, title);
    header.prepend(brand);
  }
  // macOS 会自动隐藏原生滚动条。表格超宽时显示可拖动的滑条，同步触控板和键盘滚动。
  for (const viewport of root.querySelectorAll('.xz-scroll')) {
    const content = viewport.querySelector('table, article');
    if (!content || !window.ResizeObserver) continue;
    const slider = document.createElement('input');
    slider.type = 'range';
    slider.className = 'xz-slider';
    slider.setAttribute('aria-label','左右滚动表格');
    slider.min = 0;
    slider.hidden = true;
    slider.oninput = () => { viewport.scrollLeft = slider.valueAsNumber; };
    const sync = () => { slider.value = viewport.scrollLeft; };
    viewport.addEventListener('scroll',sync,{passive:true});
    const observer = new ResizeObserver(() => {
      const width = viewport.scrollWidth - viewport.clientWidth;
      slider.hidden = width <= 1 || !viewport.clientWidth;
      viewport.classList.toggle('has-slider',!slider.hidden);
      if (!slider.hidden) {
        if (!slider.isConnected) viewport.after(slider);
        slider.max = width;
        sync();
      }
    });
    observer.observe(viewport);
    observer.observe(content);
  }
  // 详情展开后加载本镜的参考图，避免内层滚动区外的缩略图一直等待懒加载。
  for (const detail of root.querySelectorAll('details.video-detail')) {
    const loadImages = () => {
      if (!detail.open) return;
      for (const img of detail.querySelectorAll('.vd-item img')) img.loading = 'eager';
      detail.removeEventListener('toggle', loadImages);
    };
    detail.addEventListener('toggle', loadImages);
    loadImages();
  }
  // 过期或被拦截的缩略图保留图片序号，提示词和资产编号仍可核对。
  for (const image of root.querySelectorAll('.vd-item img')) {
    const fallback = () => {
      const index = document.createElement('span');
      index.className = 'vd-index';
      index.textContent = image.dataset.index;
      index.title = '缩略图暂不可用';
      image.replaceWith(index);
    };
    if (image.complete && !image.naturalWidth) fallback();
    else image.addEventListener('error', fallback, {once:true});
  }
  for (const item of root.querySelectorAll('nav button,.list-heading')) {
    const key = item.textContent.trim().slice(0,2);
    if (Object.hasOwn(icons,key)) item.prepend(icon(key));
  }
  for (const table of root.querySelectorAll('table')) {
    const labels = Array.from(table.tHead.rows[0].cells, cell => cell.textContent);
    for (const body of table.tBodies) {
      for (const row of body.rows) {
        // The second and later costume rows omit the shared character and face cells.
        const start = row.cells[0]?.colSpan > 1 ? 0 : labels.length - row.cells.length;
        for (const cell of row.cells) cell.dataset.field = labels[start + cell.cellIndex];
      }
    }
  }
  if (window.matchMedia('(hover:hover) and (pointer:fine) and (prefers-reduced-motion:no-preference)').matches) {
    let frame, pointer;
    root.addEventListener('pointermove', event => {
      pointer = event;
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        const surface = pointer.target.closest('.panel,.metric,.sidebar,.topbar,.login-card,dialog');
        if (!surface) return;
        const box = surface.getBoundingClientRect();
        surface.style.setProperty('--mx', (pointer.clientX - box.left) + 'px');
        surface.style.setProperty('--my', (pointer.clientY - box.top) + 'px');
      });
    }, {passive:true});
  }
  // Keep selectable confirmation text and field errors in place after the toast fades.
  const stack = document.createElement('div');
  stack.className = 'toast-stack';
  stack.setAttribute('aria-hidden','true');
  root.prepend(stack);
  let timer, current;
  function notify(node) {
    if (!node.textContent || node.hidden) {
      if (node === current) stack.replaceChildren();
      return;
    }
    current = node;
    const alert = document.createElement('div');
    alert.className = 'alert' + (node.matches('.error,[role=alert]') ? ' error' : '');
    alert.textContent = node.textContent;
    stack.replaceChildren(alert);
    clearTimeout(timer);
    timer = setTimeout(() => stack.replaceChildren(),6000);
  }
  const changes = new MutationObserver(records => {
    for (const {target} of records) {
      if (target.matches('p[aria-live],output[aria-live],[role=alert],#msg,[data-feedback],[data-toast],[data-size-hint]')) {
        notify(target);
      }
    }
  });
  changes.observe(root,{childList:true,subtree:true});
  const initial = root.querySelector('.status');
  if (initial) notify(initial);
})(typeof xzCardHost === 'undefined' ? document.currentScript.previousElementSibling : xzCardHost);
