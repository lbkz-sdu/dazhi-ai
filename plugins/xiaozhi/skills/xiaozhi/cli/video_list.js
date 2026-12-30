// 一张卡仅操作自己的行。切页和检索复用同一个分页器，不再请求业务接口。
const root = xzCardHost;
const rows = Array.from(root.querySelectorAll('tbody tr'));
const search = root.querySelector('input[type=search]');
const jump = root.querySelector('.vl-jump');
const pageInput = jump.querySelector('input');
const error = root.querySelector('[role=alert]');
const empty = root.querySelector('.vl-empty');
const found = root.querySelector('[data-found]');
const size = Number(root.dataset.pageSize);
const videos = Array.from(root.querySelectorAll('video'));
let matches = rows;

for (const video of videos) {
  video.addEventListener('play', () => {
    for (const other of videos) if (other !== video && !other.paused) other.pause();
  });
  video.addEventListener('error', () => { video.nextElementSibling.hidden = false; });
}

const paginate = listPager(root.querySelector('.vl-search'), 1, size, page => {
  error.hidden = true;
  error.textContent = '';
  pageInput.value = '';
  // 未显示的分镜不加载视频和封面；离开当前页时暂停，保留播放位置。
  for (const video of videos) {
    if (video.closest('tr').hidden) {
      if (!video.paused) video.pause();
    } else if (!video.hasAttribute('src')) {
      if (video.dataset.poster) video.poster = video.dataset.poster;
      video.src = video.dataset.src;
    }
  }
});
root.querySelector('[aria-label="列表分页"]').append(jump);
jump.hidden = false;
// 对话内的沙箱禁用表单提交；按钮和回车直接操作本卡的分页器。
function jumpToPage() {
  const value = pageInput.value.normalize('NFKC').trim();
  const last = Math.ceil(matches.length / size);
  if (!/^[0-9]+$/.test(value) || Number(value) < 1 || Number(value) > last) {
    error.textContent = '请输入 1 到 ' + last + ' 之间的整数页码。';
    error.hidden = false;
    pageInput.select();
    return;
  }
  paginate.goTo(Number(value));
}
jump.querySelector('button').onclick = jumpToPage;
pageInput.onkeydown = event => {
  if (event.key === 'Enter' && !event.isComposing && !event.repeat) {
    event.preventDefault();
    jumpToPage();
  }
};

function normalize(value) {
  return value.normalize('NFKC').trim().toLowerCase().replace(/\s*[-‐‑–—]\s*/g, '-');
}
function filter() {
  const query = normalize(search.value);
  const order = /^(?:分镜|第)?\s*0*([0-9]+)\s*镜?$/.exec(query);
  // 镜序精确匹配，避免搜 1 带出 10、11。带连字符的镜号也按完整编号匹配。
  const code = /^[0-9]+(?:-[0-9]+)+$/.test(query);
  matches = rows.filter(row => {
    const labels = [normalize(row.dataset.name), normalize(row.dataset.shot)];
    const match = !query || (order && row.dataset.order === order[1])
      || labels.some(label => {
        if (order) return label === query;
        // 自定义分镜名也可能包含完整镜号，如「7-1-1 海风」。
        if (code) return (label.match(/[0-9]+(?:-[0-9]+)+/g) || []).includes(query);
        return label.includes(query);
      });
    row.hidden = !match;
    return match;
  });
  paginate(matches, true);
  found.hidden = !query || !matches.length;
  found.textContent = '匹配 ' + matches.length + ' 个分镜';
  empty.hidden = matches.length > 0;
  empty.textContent = query ? '没有匹配的分镜，请更换镜号或名称。' : '暂无分镜视频';
  root.querySelector('table').hidden = !matches.length;
}
search.oninput = filter;
root.querySelector('.vl-tools').hidden = !rows.length;
filter();
