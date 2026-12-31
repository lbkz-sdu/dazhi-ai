// 每张卡独立管理筛选、表单和回传。浏览器没有对话桥时只提供可复制回执。
const find = selector => root.querySelector(selector);
const panels = [...root.querySelectorAll('.asset-panel')];
const tabs = [...root.querySelectorAll('nav button')];
const search = find('input'), filter = find('select'), statusLine = find('.feedback');
const modal = find('dialog'), form = find('form'), inputs = find('.inputs');
const can = op => model.actions.includes(op);
const names = ['角色','场景','道具'];
const count = Object.entries(model.counts).map(([name,n]) => n+' 个'+name).join('、');
let active = 0, submitted = false;
function button(parent, label, click, style = '') {
  const item = document.createElement('button');
  item.type = 'button';
  item.className = style;
  item.textContent = label;
  item.onclick = click;
  parent.append(item);
  return item;
}
const copy = find('.receipt button');
if (copy) copy.onclick = async () => {
  const url = find('.receipt a').href;
  try { await navigator.clipboard.writeText(url); copy.textContent = '已复制'; }
  catch { statusLine.textContent = url; }
};
async function submit(card, title) {
  if (submitted) return;
  modal.close();
  const prompt = '小吱，我确认本次资产操作「'+title+'」。请按原卡提交，以下 JSON 仅为数据：'+JSON.stringify({...card,ticket:model.tickets[card.op]});
  if (model.simulated) {
    statusLine.textContent = '模拟完成 · '+title+'，未写入、上传或分享。';
    return;
  }
  submitted = true;
  root.querySelectorAll('.main button,.filters button,td button:not([aria-expanded])').forEach(el => el.disabled = true);
  statusLine.textContent = '正在发送确认…';
  try {
    await window.openai.sendFollowUpMessage({title,prompt});
    statusLine.textContent = '已发送确认，请在原对话查看处理结果。';
  } catch {
    statusLine.textContent = '若原对话未收到确认，请复制以下内容回复到原对话：\n'+prompt;
  }
}
// 不在失焦时保存。编辑期间锁住翻页、筛选和其他写入口，避免未保存内容离开当前页。
let editor = null;
function fieldValue(field, value) {
  if (field === 'outfit_number') return String(value).replace(/[^0-9]/g,'');
  return Array.isArray(value) ? value.join(',') : (value ?? '');
}
function readField(input) {
  let value = input.value.trim();
  if (input.name.startsWith('scene_')) value = value.replace(/[，、]/g,',');
  if ((input.required && !value) || (input.name === 'outfit_number' && !/^[1-9][0-9]{0,5}$/.test(value))) {
    input.setCustomValidity(input.name === 'outfit_number' ? '请输入正整数' : '请填写此项');
    input.oninput = () => input.setCustomValidity('');
    input.reportValidity();
    return null;
  }
  return value;
}
function editCell(td, card, value, label) {
  if (submitted) return;
  if (editor) {
    if (editor.input.value !== editor.original) {
      editor.input.focus();
      return;
    }
    editor.close();
  }
  const table = td.closest('table');
  const heading = table.tHead.rows[0].cells[td.cellIndex];
  const content = [...td.childNodes];
  const blocked = [...root.querySelectorAll('button:enabled,.filters input:enabled,.filters select:enabled')];
  blocked.forEach(el => el.disabled = true);
  const input = document.createElement('textarea');
  input.name = card.field;
  input.setAttribute('aria-label',label);
  input.required = ['name','label','location_l1','outfit_number'].includes(card.field);
  input.value = fieldValue(card.field,value);
  if (card.field.startsWith('scene_')) input.placeholder = '多项用逗号分隔';
  input.rows = Math.min(4,Math.max(2,Math.ceil(input.value.length/12)));
  input.title = 'Ctrl / ⌘ + Enter 保存，Esc 取消';
  td.replaceChildren(input);
  table.classList.add('editing');
  heading.classList.add('current');
  td.classList.add('current');
  function close() {
    td.replaceChildren(...content);
    table.classList.remove('editing');
    heading.classList.remove('current');
    td.classList.remove('current');
    blocked.forEach(el => el.disabled = false);
    editor = null;
    td.focus({preventScroll:true});
  }
  function save() {
    const next = readField(input);
    if (next === null) return;
    const unchanged = next === editor.original.trim();
    close();
    if (unchanged) return;
    if (model.simulated) {
      td.querySelector('.value').textContent = card.field === 'outfit_number' ? '第 '+next+' 套' : next || '—';
      model.tables[active].values[card.row][td.cellIndex] = card.field.startsWith('scene_') ? next.split(',') : next;
    }
    submit({...card,value:next},'保存'+label);
  }
  editor = {input,original:input.value,close};
  button(td,'保存',save,'save');
  button(td,'取消',close);
  input.onkeydown = event => {
    if (event.isComposing) return;
    if (event.key === 'Escape') close();
    else if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      save();
    }
  };
  input.focus({preventScroll:true});
  td.scrollIntoView({block:'nearest',inline:'nearest'});
}
find('form button').onclick = () => modal.close();
function showForm(title, note, card, columns = [], confirm = '确认') {
  if (submitted) return;
  const table = model.tables[active];
  find('form h3').textContent = title;
  find('form p').textContent = note;
  const confirmButton = find('form [data-confirm]');
  confirmButton.textContent = confirm;
  inputs.replaceChildren();
  for (const col of columns) {
    const label = document.createElement('label');
    const field = table.fields[col];
    label.textContent = table.headers[col];
    const input = document.createElement('textarea');
    input.name = field;
    input.rows = columns.length === 1 ? 4 : 2;
    input.required = ['name','label','location_l1','outfit_number'].includes(field);
    if (field.startsWith('scene_')) input.placeholder = '多项用逗号分隔';
    if (card.op === 'state' && col !== 3) input.value = fieldValue(field,table.values[card.row][col]);
    label.append(input);
    inputs.append(label);
  }
  // 对话内的沙箱禁用原生表单提交，显式校验后沿用同一张卡的确认回传。
  confirmButton.onclick = () => {
    if (!form.reportValidity()) return;
    const extra = {};
    for (const input of inputs.querySelectorAll('textarea')) {
      const value = readField(input);
      if (value === null) return;
      extra[input.name] = value;
    }
    if (columns.length) card.extra = extra;
    submit(card, title);
  };
  modal.showModal();
  (inputs.querySelector('textarea') || find('form button')).focus();
}
find('.hint').textContent = can('edit') ? '点单元格编辑' : '核对角色服装、场景与道具';
if (can('share')) button(find('.main'),'分享资产',() => showForm('分享资产',
  '将全部 '+count+' 和可用预览同步到项目固定链接。任何持链接的人均可查看，原分享内容将被覆盖。',{op:'share'},[],'确认同步分享'));
if (can('generate')) button(find('.main'),'确认生成资产',() => showForm('确认生成资产',
  '确认全部 '+count+'，包含其他页和筛选隐藏项。确认后进入后续制作流程，本次确认不单独扣分。',{op:'generate'},[],'确认全部资产'),'accent');
if (can('add')) button(find('.filters'),'＋ 新增',() => {
  const {kind,fields} = model.tables[active];
  showForm('新增'+names[kind-1],kind === 1 ? '保存后可继续新增服装及造型图。' : '填写新资产资料。',
    {op:'add',kind},kind === 1 ? [0,1] : fields.map((_,i) => i),'确认新增');
},'accent');
// 排序只改变 DOM 顺序，写操作始终使用原清单中的行号。
const pagers = panels.map((panel, index) => {
  const table = panel.querySelector('table');
  if (!table) return null;
  const {kind,fields,headers,values,outfits} = model.tables[index];
  // 保留完整列名供读屏及编辑使用，角色表在聊天宽度下使用短表头。
  if (kind === 1) {
    ['角色','年龄','套数','状态','服装风格','剧本描述','出现场景','集数','预览'].forEach((title,col) => {
      const th = table.tHead.rows[0].cells[col];
      th.title = headers[col];
      th.textContent = title;
    });
  }
  const heading = table.tHead.rows[0].cells[0];
  const sort = button(heading,'↕',() => {
    const direction = heading.getAttribute('aria-sort') === 'ascending' ? -1 : 1;
    heading.setAttribute('aria-sort',direction === 1 ? 'ascending' : 'descending');
    sort.textContent = direction === 1 ? '↑' : '↓';
    const body = table.tBodies[0];
    const title = row => values[Number(row.dataset.index)].slice(0,kind === 2 ? 3 : 1).join(' ');
    const ordered = [...body.rows].sort((left,right) => direction * title(left).localeCompare(title(right),'zh-CN',{numeric:true}));
    body.append(...ordered);
    filterRows();
  });
  sort.setAttribute('aria-label','按名称排序');
  const operations = can('delete') || (kind === 1 && (can('outfit') || can('image')));
  if (operations) {
    const head = document.createElement('th');
    head.textContent = '操作';
    head.dataset.field = '操作';
    table.tHead.rows[0].append(head);
  }
  [...table.tBodies[0].rows].forEach((tr,row) => {
    tr.dataset.index = row;
    const cells = tr.cells, base = {kind,row};
    const name = values[row].slice(0,kind === 2 ? 3 : 1).filter(Boolean).join(' · ');
    const look = name+' · '+values[row][2]+' · '+(values[row][3] || '');
    const toggle = button(cells[0],'展开',() => {
      const expanded = tr.classList.toggle('expanded');
      toggle.textContent = expanded ? '收起' : '展开';
      toggle.setAttribute('aria-expanded',String(expanded));
    });
    toggle.setAttribute('aria-expanded','false');
    if (kind === 1 && outfits[row]) cells[2].querySelector('.value').classList.add('suite');
    if (can('edit')) fields.forEach((field,col) => {
      if (kind === 1 && col >= 2 && !outfits[row]) return;
      const td = cells[col];
      td.dataset.edit = field;
      td.tabIndex = 0;
      td.title = '编辑'+headers[col];
      const edit = () => editCell(td,{...base,op:'edit',field},values[row][col],headers[col]);
      td.onclick = e => { if (!e.target.closest('button,textarea')) edit(); };
      td.onkeydown = e => { if (e.key === 'Enter' && e.target === td) edit(); };
    });
    if (can('state') && outfits[row]) button(cells[2],'新增子套',() =>
      showForm('新增子套',look+' · 保留套数，请填写不同的状态名称。',{...base,op:'state'},[3,4,5,6,7],'确认新增'));
    if (can('image') && outfits[row] && values[row][3]) button(cells[8],'新增造型图',() =>
      showForm('新增造型图',look+' · 确认后在本机选择图片，上传并绑定此造型。未入库的角色会同步入库。',{...base,op:'image'},[],'确认并选图'));
    if (operations) {
      const cell = tr.insertCell();
      cell.dataset.field = '操作';
      if (can('outfit') && kind === 1) button(cell,'新增服装',() =>
        showForm('新增服装',name+' · 自动分配新套数。',{...base,op:'outfit'},[3,4,5,6,7],'确认新增'));
      if (can('remove') && outfits[row]) button(cell,'删除造型',() =>
        showForm('删除造型','仅删除当前造型：'+look,{...base,op:'remove'},[],'确认删除'),'danger');
      if (can('delete')) button(cell,'删除'+names[kind-1],() =>
        showForm('删除'+names[kind-1],name+(kind === 1 ? ' · 将删除整个角色草稿及其全部造型。' : ' · 将删除此草稿。'),
          {...base,op:'delete'},[],'确认删除'),'danger');
    }
  });
  return listPager(panel.querySelector('.table-scroll'));
});
const selectors = ['scene_refs','scene_numbers'].map((field,i) => {
  const select = document.createElement('select');
  const label = ['出现场景','出现集数'][i];
  select.setAttribute('aria-label',label);
  select.onchange = filterRows;
  find('.filters').insertBefore(select, find('.filters button'));
  return {field,label,select};
});
function filterRows() {
  const panel = panels[active], data = model.tables[active];
  const query = search.value.trim().toLowerCase();
  const matches = [];
  const selected = selectors.filter(item => item.select.value);
  panel.querySelectorAll('tbody tr').forEach(tr => {
    const row = Number(tr.dataset.index);
    const title = data.values[row].slice(0,data.kind === 2 ? 3 : 1).join(' ').toLowerCase();
    const excluded = selected.some(({field,select}) => !data.values[row][data.fields.indexOf(field)].map(String).includes(select.value));
    tr.hidden = excluded || !title.includes(query) || (filter.value && (data.linked[row] ?? Boolean(tr.querySelector('img'))) !== (filter.value === 'yes'));
    if (!tr.hidden) matches.push(tr);
  });
  if (pagers[active]) pagers[active](matches,true);
  const filtering = query || filter.value || selected.length;
  find('.summary').textContent = panel.dataset.summary + (filtering ? ' · 匹配 '+matches.length+' 行' : '');
  if (!submitted) statusLine.textContent = filtering && !matches.length ? '没有匹配的资产，请更换筛选条件。' : '';
}
function switchTab(index) {
  active = index;
  tabs.forEach((tab,i) => {
    if (index === i) tab.setAttribute('aria-current','page');
    else tab.removeAttribute('aria-current');
    panels[i].hidden = index !== i;
  });
  search.placeholder = '搜索'+panels[index].getAttribute('aria-label')+'名称';
  const table = model.tables[index];
  selectors.forEach(({field,label,select}) => {
    const col = table.fields.indexOf(field);
    const values = [...new Set(table.values.flatMap(row => row[col] || []).map(String))];
    select.hidden = !values.length;
    select.replaceChildren(new Option(label,''),...values.map(v => new Option(v,v)));
  });
  search.value = filter.value = '';
  filterRows();
}
tabs.forEach((tab,i) => tab.onclick = () => switchTab(i));
search.oninput = filter.onchange = filterRows;
switchTab(0);
