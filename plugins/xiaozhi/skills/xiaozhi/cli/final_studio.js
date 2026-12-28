// 内嵌卡和浏览器共用同一份快照。选片回传只请求预览，提交只引用私有计划。
function studio() {
  const labels = {
    share: '分享',
    'auto-bgm': '生成 BGM',
    stitch: '视频拼接',
    transcode: '视频转码',
    watermark: '添加水印',
    dub: '视频翻配',
    'apply-bgm': '设置音频',
    upload: '上传成片',
  };
  const batchKeys = {
    compose: 'stitch',
    transcode: 'transcode',
    watermark: 'watermark',
    dubbing: 'dub',
    generate_bgm: 'auto-bgm',
    set_bgm: 'apply-bgm',
  };
  const key = batchKeys[d.operation || d.batch?.action] || d.action;
  const directory = key === 'folders',
    marks = key === 'watermarks',
    versionsOnly = key === 'versions';
  if (!directory && !versionsOnly && !marks && !labels[key] && key !== 'watermark-upload') return false;
  const paths = {
    share:
      'M8 11 16 6M8 13l8 5M8 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0M22 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M22 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    'auto-bgm': 'M9 17V6l11-3v12M9 10l11-3M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    stitch: 'M3 4h18v16H3zM8 4v16M16 4v16M3 9h5m8 0h5M3 15h5m8 0h5',
    transcode: 'M3 8h17l-4-4m5 12H4l4 4',
    watermark: 'M3 4h18v16H3zM3 17l6-6 4 4 3-3 5 5M16 8a1 1 0 1 1-2 0 1 1 0 0 1 2 0',
    dub: 'M3 6h12M9 3v3m3 0Q10 14 4 16m2-7q2 4 6 6m0 6 5-12 5 12m-8-4h6',
    'apply-bgm': 'M3 10v4m4-9v14m5-16v18m5-15v12m4-8v4',
    upload: 'M12 16V3m-5 5 5-5 5 5M3 15v5h18v-5',
    folder: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
    time: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
    refresh: 'M19 10a8 8 0 1 0-1 7m1-13v6h-6',
    check: 'M4 12l5 5L20 6',
    play: 'M7 4v16l13-8Z',
    close: 'M6 6l12 12M6 18 18 6',
  };
  function icon(parent, k) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    path.setAttribute('d', paths[k]);
    svg.append(path);
    parent.prepend(svg);
  }
  const shell = $('.shell'),
    top = $('.topbar');
  root.classList.add('fs', directory ? 's-directory' : 's-receipt');
  $('h2').textContent = d.project_name;
  $('.topbar .pill').remove();
  if (d.demo) el(top, 'span', '示例 · 不会提交', 's-demo');
  const body = document.createElement('div');
  body.className = 's-body';
  shell.replaceChildren(top, body, feedback);
  const heading = el(body, 'div', undefined, 's-heading');
  el(heading, 'h3', labels[key] || d.title);
  const note = (box, text) => el(box, 'div', text, 's-muted');
  const line = (box) => el(box, 'div', undefined, 's-row');
  const filename = (v) => v.storyboard_alias || v.video?.storyboard_alias || v.file || v.title || v.name || '';
  const title = (v) => [episode(v), filename(v)].filter(Boolean).join(' · ');
  const selectionLabel = (v) => [folderLabel(v), title(v)].filter(Boolean).join(' · ');
  const clock = (s) =>
    s > 0 ? String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(Math.floor(s) % 60).padStart(2, '0') : '';
  const size = (b) => (b > 0 ? (b / 1048576).toFixed(1) + ' MB' : '');
  const duration = (v) => clock(v.duration_ms ? v.duration_ms / 1000 : v.duration || v.video?.duration);
  function badge(box, text, cls = '') {
    el(box, 'span', text, 's-status ' + cls);
  }
  function folderNote(box, name) {
    if (!name) return;
    const row = el(box, 'div', name, 's-source');
    icon(row, 'folder');
  }
  function request(b, prompt, params) {
    if (d.demo) {
      feedback.textContent = '这是展示用卡片，没有执行操作。';
      return;
    }
    return send(b, prompt, params);
  }
  function picture(box, v) {
    const url = v.media_url || v.video?.media_url;
    if (!(d.demo && v.poster) && !/^https?:\/\//i.test(url)) return;
    const frame = el(box, 'div', undefined, 's-media');
    if (d.demo && v.poster) {
      const img = el(frame, 'img');
      img.src = v.poster;
      img.alt = title(v);
    } else {
      player(frame, 'video', url);
      const video = frame.querySelector('video');
      video.preload = 'metadata';
      video.playsInline = true;
      video.setAttribute('aria-label', title(v) || '视频预览');
      // 缩略图只留播放入口，点开后使用原生播放器。收起时停止播放，保留当前播放位置。
      if (!box.classList.contains('s-feature')) {
        video.controls = false;
        const toggle = button(
          frame,
          '',
          () => {
            if (video.controls) {
              video.pause();
              setExpanded(false);
            } else {
              setExpanded(true);
              video.play().catch(() => {
                if (video.controls && !video.error) feedback.textContent = '请在播放器中点击播放。';
              });
            }
          },
          's-toggle',
        );
        function setExpanded(open) {
          video.controls = open;
          box.classList.toggle('s-expanded', open);
          toggle.setAttribute('aria-expanded', String(open));
          toggle.setAttribute('aria-label', (open ? '收起视频' : '播放视频') + ' · ' + title(v));
          toggle.replaceChildren();
          icon(toggle, open ? 'close' : 'play');
        }
        setExpanded(false);
        video.addEventListener('error', () => {
          setExpanded(false);
          toggle.remove();
        });
      }
      // 首帧可能是黑场，只在尚未播放的预览中定位到开头的可视画面。
      video.addEventListener(
        'loadedmetadata',
        () => {
          if (video.paused && video.currentTime === 0 && video.duration > 0.5) video.currentTime = 0.4;
        },
        { once: true },
      );
    }
  }
  function paged(box, rows, draw, limit = 5) {
    const container = el(box, 'div'),
      nav = el(box, 'div', undefined, 's-pagination');
    let page = 0;
    function paint() {
      container.replaceChildren();
      nav.replaceChildren();
      draw(container, rows.slice(page * limit, (page + 1) * limit), page * limit);
      if (!rows.length) el(container, 'div', '暂无记录', 's-empty');
      if (rows.length > limit) {
        button(nav, '上一页', () => {
          page--;
          paint();
        }).disabled = page === 0;
        note(nav, page + 1 + ' / ' + Math.ceil(rows.length / limit));
        button(nav, '下一页', () => {
          page++;
          paint();
        }).disabled = (page + 1) * limit >= rows.length;
      }
    }
    paint();
    return paint;
  }
  function select(box, caption, options) {
    const node = el(box, 'select');
    node.setAttribute('aria-label', caption);
    for (const [value, text] of options) el(node, 'option', text).value = value;
    return node;
  }
  function field(box, caption, value = '', type = 'text') {
    const label = el(box, 'label', caption),
      input = el(label, 'input');
    input.type = type;
    input.value = value;
    return input;
  }
  if (d.warning) el(body, 'div', d.warning, 'f-alert');
  // 文件夹查询只展示已有原片。进入目录仍使用原编号，重名也不串片。
  if (versionsOnly) {
    const total = d.metrics?.原片;
    note(heading, d.items.length + ' 个文件夹' + (total != null ? ' · ' + total + ' 条原片' : ''));
    const filters = el(body, 'div', undefined, 's-head');
    const search = el(filters, 'input', undefined, 's-find');
    search.type = 'search';
    search.placeholder = '搜索文件夹';
    search.setAttribute('aria-label', '搜索文件夹');
    const states = [...new Set(d.items.map((v) => v.folder_status).filter(Boolean))];
    const status = select(filters, '状态', [['', '全部状态'], ...states.map((s) => [s, s])]);
    status.hidden = states.length < 2;
    filters.hidden = d.items.length <= 5;
    const results = el(body, 'div');
    function filterFolders() {
      results.replaceChildren();
      const term = search.value.trim().toLowerCase();
      const rows = d.items.filter(
        (v) => (!status.value || v.folder_status === status.value) && folderLabel(v).toLowerCase().includes(term),
      );
      paged(results, rows, (box, items) => {
        box.className = 's-list s-versions';
        for (const v of items) {
          const row = el(box, 'article', undefined, 's-line');
          icon(el(row, 'span', undefined, 's-folder-icon'), 'folder');
          const info = el(row, 'div', undefined, 's-info');
          const name = line(info);
          el(name, 'strong', folderLabel(v) || v.title);
          if (v.folder_status) badge(name, v.folder_status, v.folder_status === '待封版' ? 'wait' : '');
          const preview = (v.episode_preview || [])
            .filter((item) => duration(item))
            .map((item) => episode(item) + ' ' + duration(item));
          const times = el(info, 'div', undefined, 's-episodes s-muted');
          for (const label of [...(v.notes || []), ...preview]) el(times, 'span', label);
          const visit = button(row, '查看原片', (b) => request(b, '查看小吱成片目录', { version: v.version }));
          visit.setAttribute('aria-label', '查看原片 · ' + (folderLabel(v) || v.title));
        }
      });
    }
    search.oninput = status.onchange = filterFolders;
    filterFolders();
    return true;
  }
  if (directory) {
    const dirs = d.directories,
      chosen = new Map();
    const refresh = button(heading, '刷新', (b) =>
      request(b, '查看小吱成片目录', dir.version ? { version: dir.version } : {}),
    );
    icon(refresh, 'refresh');
    const layout = el(body, 'div', undefined, 's-layout'),
      side = el(layout, 'div', undefined, 's-folders');
    const main = el(layout, 'div', undefined, 's-main'),
      bar = el(main, 'div', undefined, 's-head');
    // 宽屏用侧栏选目录，窄屏在列表标题处切换，两个入口共用当前目录。
    const folderTitle = el(bar, 'div', undefined, 's-directory-title');
    const headingText = el(folderTitle, 'strong');
    const browse = el(folderTitle, 'label', undefined, 's-browse');
    icon(browse, 'folder');
    const currentName = el(browse, 'span');
    currentName.setAttribute('aria-hidden', 'true');
    const picker = select(
      browse,
      '成片目录',
      dirs.map((v, i) => [i, v.name + '  ·  ' + v.count]),
    );
    const count = el(folderTitle, 'span', undefined, 's-count');
    const versions = dirs.filter((x) => x.version);
    const filter = select(bar, '筛选来源文件夹', [['', '全部来源文件夹'], ...versions.map((x) => [x.version, x.name])]);
    const search = el(bar, 'input', undefined, 's-find');
    search.type = 'search';
    search.placeholder = '搜索集数、名称或备注';
    search.setAttribute('aria-label', '搜索成片');
    const content = el(main, 'div'),
      summary = el(main, 'div', undefined, 's-row');
    // 先在目录中选片，工具与参数紧跟选择范围。宽窄布局共用同一份选片状态。
    const tools = el(main, 'div', undefined, 's-tools');
    const config = el(main, 'div', undefined, 's-config');
    summary.classList.add('s-selection');
    tools.setAttribute('role', 'group');
    tools.setAttribute('aria-label', '成片操作');
    let dir = versions.find((x) => x.version === d.version) || dirs.find((x) => x.count) || dirs[0],
      action = '';
    const folderButtons = dirs.map((v, i) => {
      if (!i || (v.folder === 'edit' && versions.length))
        el(side, 'div', v.version ? '原片文件夹' : '处理结果', 's-legend');
      const b = button(side, v.name, () => open(v));
      icon(b, 'folder');
      el(b, 'span', v.count);
      return b;
    });
    const actions = Object.entries(labels).map(([k, label]) => {
      const b = button(
        tools,
        label,
        () => {
          action = action === k ? '' : k;
          configure();
        },
        k === 'upload' ? 'primary' : '',
      );
      if (d.actions && !d.actions.includes(k)) {
        b.disabled = true;
        b.title = '当前账号或服务未开放';
      }
      icon(b, k);
      b.dataset.action = k;
      return b;
    });
    function open(v) {
      if (dir === v) return;
      dir = v;
      filter.value = '';
      search.value = '';
      chosen.clear();
      action = '';
      renderDirectory();
      configure();
    }
    picker.onchange = () => open(dirs[picker.value]);
    filter.onchange = () => {
      chosen.clear();
      renderDirectory();
      configure();
    };
    search.oninput = renderDirectory;
    function selection() {
      const values = [...chosen.values()];
      const refs = values.map((v) => (v.project_video_id ? 'source:' + v.project_video_id : 'video:' + v.id));
      const ids = values.filter((v) => !v.project_video_id).map((v) => v.id);
      const source_ids = values.filter((v) => v.project_video_id).map((v) => v.project_video_id);
      return { refs, ids, source_ids };
    }
    function configure() {
      summary.replaceChildren();
      config.replaceChildren();
      feedback.textContent = '';
      actions.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.action === action)));
      const { refs, ids, source_ids } = selection();
      if (refs.length) {
        const selected = [...chosen.values()];
        const seq = selected.map((v) => (dir.version && episode(v) ? episode(v) : selectionLabel(v)));
        const label = '已选 ' + refs.length + ' 条';
        if (seq.length > 4) detail(summary, label + ' · 查看顺序', selected.map(selectionLabel).join(' → '));
        else note(summary, label + ' · ' + seq.join(' → '));
        button(summary, '清空选择', () => {
          chosen.clear();
          renderDirectory();
          configure();
        });
      } else if (!action && ['source', 'edit', 'dub', 'legacy'].includes(dir.folder))
        note(summary, '按处理顺序选择视频，再选择下方操作。');
      if (!action) return;
      const needs = !['share', 'upload'].includes(action);
      if (needs && !refs.length) {
        note(config, '请先在原片或生成目录选择视频。');
        return;
      }
      const args = {};
      if (['stitch', 'watermark', 'transcode'].includes(action)) args.groups = [refs];
      else if (needs) {
        if (ids.length) args.ids = ids;
        if (source_ids.length) args.source_ids = source_ids;
        if (['auto-bgm', 'apply-bgm'].includes(action) && dir.folder !== 'source' && dir.folder !== 'legacy') {
          note(config, '请切换到原片文件夹选择视频。');
          return;
        }
        if (action === 'dub' && dir.folder === 'dub') {
          note(config, '请选择原片或生成成片进行翻配。');
          return;
        }
      }
      const controls = line(config);
      let read = () => ({});
      if (action === 'share') {
        if (!['source', 'edit', 'audio', 'dub'].includes(dir.folder)) {
          note(controls, '该目录不能分享，请选择原片、生成成片、生成音频或成片翻配。');
          return;
        }
        args.folder = dir.folder;
        if (dir.version) args.version = dir.version;
        note(config, '分享整个物理目录，包含未展示文件，筛选和勾选不限制范围。');
        const expires = select(controls, '有效期', [
          [604800, '有效期 7 天'],
          [86400, '有效期 1 天'],
          [2592000, '有效期 30 天'],
          [0, '永久有效'],
        ]);
        read = () => ({ expires_in: +expires.value });
      } else if (action === 'upload') {
        note(config, '上传到「' + d.next_folder_name + '」。只读取你指定的本地文件。');
        const file = field(controls, '本地文件或目录路径'),
          ep = field(controls, '单文件集号（目录留空）', '', 'number');
        read = () =>
          ep.value
            ? { file: file.value, episode: +ep.value, version: d.next_version }
            : { dir: file.value, version: d.next_version };
      } else if (action === 'transcode') {
        const codec = select(el(controls, 'label', '视频编码'), '视频编码', [
          ['H264', 'H.264'],
          ['H265', 'H.265'],
        ]);
        const target = field(controls, '目标码率 Mbps', 4.5, 'number'),
          peak = field(controls, '峰值码率 Mbps', 5, 'number');
        target.step = peak.step = '0.1';
        read = () => ({ codec: codec.value, target_bitrate_mbps: +target.value, max_bitrate_mbps: +peak.value });
      } else if (action === 'stitch') {
        const name = field(controls, '拼接文件名（选填）');
        read = () => (name.value.trim() ? { names: [name.value.trim()] } : {});
      } else if (action === 'dub') {
        const lang = select(el(controls, 'label', '目标语言'), '目标语言', [
          ['', '请选择语言'],
          ...Object.entries(d.languages),
        ]);
        const boost = select(el(controls, 'label', '对白增强'), '对白增强', [
          ['off', '关闭'],
          ['low', '低'],
          ['medium', '中'],
          ['high', '高'],
        ]);
        read = () => ({ language: lang.value, enhancement: boost.value });
      } else if (action === 'apply-bgm') {
        const audio = select(el(controls, 'label', '选择音轨'), '选择音轨', [
          ['', '请选择音轨'],
          ...d.items
            .filter((v) => v.folder === 'audio')
            .flatMap((v) =>
              (v.audios || [])
                .filter((a) => a.audio_url)
                .map((a) => [v.id + ',' + a.media_id, selectionLabel(v) + ' · #' + a.media_id]),
            ),
        ]);
        read = () => {
          const [audio_id, media_id] = audio.value.split(',').map(Number);
          return { audio_id, media_id };
        };
      } else if (action === 'auto-bgm') {
        const prompt = field(controls, '配乐要求（选填）'),
          volume = field(controls, '音量', 15, 'number');
        read = () => ({ ...(prompt.value ? { prompt: prompt.value } : {}), loudness_rate: +volume.value });
      }
      button(
        config,
        action === 'watermark' ? '选择公共水印' : '预览' + labels[action],
        (b) => {
          const values = { ...args, ...read() };
          if (
            (action === 'upload' && !values.file?.trim() && !values.dir?.trim()) ||
            (action === 'dub' && !values.language) ||
            (action === 'apply-bgm' && !values.media_id)
          ) {
            feedback.textContent = '请先补全参数。';
            return;
          }
          request(b, '预览小吱成片操作', { action: action === 'watermark' ? 'watermarks' : action, ...values });
        },
        'primary',
      );
    }
    function renderDirectory() {
      picker.value = dirs.indexOf(dir);
      headingText.textContent = currentName.textContent = dir.name;
      browse.title = dir.name + ' · 切换目录';

      folderButtons.forEach((b, i) => {
        if (dirs[i] === dir) b.setAttribute('aria-current', 'true');
        else b.removeAttribute('aria-current');
      });
      filter.hidden = !!dir.version || !versions.length;
      const term = search.value.trim().toLowerCase();
      const rows = d.items.filter(
        (v) =>
          v.folder === dir.folder &&
          (!dir.version || v.version === dir.version) &&
          (!filter.value || v.version === +filter.value || v.versions?.includes(+filter.value)) &&
          [selectionLabel(v), v.curtain_order, v.mark_text, v.language].join(' ').toLowerCase().includes(term),
      );
      count.textContent = rows.length + ' 条';
      content.replaceChildren();
      const paint = paged(
        content,
        rows,
        (grid, items) => {
          grid.className = 's-grid';
          for (const v of items) {
            const card = el(grid, 'article'),
              ref = v.project_video_id ? 's' + v.project_video_id : 'v' + v.id;
            if (chosen.has(ref)) card.className = 'picked';
            if (v.folder !== 'audio') picture(card, v);
            const info = el(card, 'div', undefined, 's-info'),
              head = line(info);
            el(head, 'strong', title(v) || dir.name);
            const ok = [1, 2, 3].includes(+v.second_state);
            badge(
              head,
              ok ? '已完成' : +v.second_state === 0 ? '正在生成中' : v.state === 'cancelled' ? '已取消' : '失败',
              ok ? '' : +v.second_state === 0 ? 'busy' : 'bad',
            );
            if (v.folder === 'audio') {
              for (const a of v.audios || []) player(info, 'audio', a.audio_url);
            }
            const meta = [
              duration(v),
              dir.version && dir.name === folderLabel(v) ? '' : folderLabel(v),
              v.language,
              v.final_mix?.clips?.length ? '已选 ' + v.final_mix.clips.length + ' 条音轨' : '',
              v.mark_text,
            ].filter(Boolean);
            if (meta.length) note(info, meta.join('  ·  '));
            if (v.failure_reason || v.error) el(info, 'div', v.failure_reason || v.error, 'f-bad');
            if (['source', 'edit', 'dub', 'legacy'].includes(dir.folder)) {
              const row = line(info);
              row.classList.add('s-choices');
              const choose = button(
                row,
                chosen.has(ref) ? '已选 ' + ([...chosen.keys()].indexOf(ref) + 1) : '选择视频',
                () => {
                  if (chosen.has(ref)) chosen.delete(ref);
                  else chosen.set(ref, v);
                  paint();
                  configure();
                },
                's-choice',
              );
              choose.disabled = !ok || !v.media_url || (!!v.project_video_id && !v.editable);
              choose.setAttribute('aria-pressed', String(chosen.has(ref)));
              if (chosen.has(ref)) icon(choose, 'check');
              button(row, '查看详情', (b) =>
                request(
                  b,
                  '查看项目成片详情',
                  v.project_video_id ? { source_id: v.project_video_id } : { video_id: v.id },
                ),
              );
            } else if (v.batch_id)
              button(info, '查看批次', (b) => request(b, '查询成片批次', { batch_id: v.batch_id }));
          }
        },
        4,
      );
    }
    renderDirectory();
    configure();
    return true;
  }
  if (marks) {
    const opacity = field(heading, '不透明度（%）', 50, 'number');
    opacity.min = 0;
    opacity.max = 100;
    paged(
      body,
      d.items,
      (grid, rows) => {
        grid.className = 's-grid';
        for (const w of rows) {
          const card = el(grid, 'article'),
            box = el(card, 'div', undefined, 's-media');
          if (/^https:\/\//i.test(w.preview_url)) {
            const img = el(box, 'img');
            img.src = w.preview_url;
            img.alt = w.name;
          }
          const info = el(card, 'div', undefined, 's-info');
          el(info, 'strong', w.name);
          button(info, '选用水印', (b) => {
            if (!opacity.value || !opacity.checkValidity()) {
              feedback.textContent = '请输入 0 到 100 的整数。';
              return;
            }
            request(b, '预览小吱成片操作', {
              action: 'watermark',
              watermark_url: w.url,
              opacity: +opacity.value,
              ...(d.groups ? { groups: d.groups } : {}),
            });
          });
        }
      },
      4,
    );
    return true;
  }
  const plan = !!d.confirm_card,
    pending = !!d.pending,
    failed = d.failed || 0;
  const cancelled = d.items.filter((v) => v.state === 'cancelled').length;
  const ok = d.items.filter((v) => !v.error && !v.skip && (v.state === 'success' || v.outcome === '已完成')).length;
  const total = d.items.length,
    first = d.items.find((v) => v.body) || d.items[0] || {},
    batch = d.batch || {};
  const partial = failed || cancelled || d.skipped;
  const status =
    d.uncertain || d.items.some((v) => v.state === 'unknown')
      ? '待核实'
      : plan
        ? '待确认'
        : pending
          ? '正在生成中'
          : !total
            ? '暂无结果'
            : partial
              ? ok
                ? '部分完成'
                : cancelled
                  ? '已取消'
                  : failed
                    ? '处理失败'
                    : '已跳过'
              : '已完成';
  badge(heading, status, plan || status === '待核实' || !total ? 'wait' : pending ? 'busy' : partial ? 'bad' : '');
  // 单条完成时用主播放器和文件信息承担结果展示，批量与异常保留计数及逐项状态。
  const single = total === 1 && !partial && !pending && status === '已完成';
  const featureVideo =
    single && (first.poster || /^https?:\/\//i.test(first.media_url || first.video?.media_url || ''));
  const clips = first.inputs_view || [];
  const ordered = key === 'stitch' && plan;
  const seconds =
    clips.length && clips.every((v) => +v.duration > 0) ? clips.reduce((sum, v) => sum + Number(v.duration), 0) : 0;
  const points = (value) => Number(value).toLocaleString('zh-CN') + ' 积分';
  const metrics = el(body, 'div', undefined, 's-params');
  function param(name, value, cls) {
    if (value == null || value === '') return;
    const box = el(metrics, 'div', undefined, 's-param');
    note(box, name);
    el(box, 'b', value, cls);
  }
  const cfg = first.body?.options || first.options || {};
  const count = d.items.reduce((n, v) => n + (v.inputs_view?.length || 0), 0);
  const destinations = {
    'auto-bgm': '生成成片 / 生成音频',
    stitch: '视频拼接',
    transcode: '视频转码',
    watermark: '添加水印',
    dub: '成片翻配',
  };
  const settings = first.body?.dubbing_config;
  if (plan) {
    if (key === 'share') {
      const t = first.body.expires_in;
      param('有效期', !t ? '永久' : t % 86400 === 0 ? t / 86400 + ' 天' : t + ' 秒');
      param('下载次数', first.body.download_limit || '不限');
      param('访问密码', first.notes?.at(-1) || '无密码');
    } else {
      param(count ? '输入视频' : '处理范围', count ? count + ' 条' : d.planned + ' 项');
      if (ordered) {
        param('拼接输出', d.planned + ' 条');
        if (total === 1 && seconds) param('预计时长', clock(seconds));
      }
      if (key === 'transcode') {
        param('视频编码', cfg.codec);
        param('目标 / 峰值码率', cfg.target_bitrate_mbps + ' / ' + cfg.max_bitrate_mbps + ' Mbps');
      }
      if (key === 'watermark')
        param('不透明度', cfg.watermark_opacity != null ? cfg.watermark_opacity + '%' : '沿用原设置');
      if (key === 'auto-bgm') {
        param('配乐音量', batch.audio_config?.loudness_rate);
        param(
          '音频格式',
          [
            batch.output_format?.toUpperCase(),
            batch.audio_config?.sample_rate ? batch.audio_config.sample_rate + ' Hz' : '',
          ]
            .filter(Boolean)
            .join(' · '),
        );
      }
      if (key === 'dub') {
        param('目标语言', d.languages?.[settings?.target_language] || settings?.target_language);
        param('对白增强', { off: '关闭', low: '低', medium: '中', high: '高' }[settings?.dialogue_enhancement]);
      }
      if (key === 'apply-bgm') {
        param('起点', '00:00');
        param('保存方式', '替换背景音乐');
      }
      if (key === 'upload') {
        param('上传目录', first.body.target?.folder_name);
        param('文件总量', size(d.items.reduce((n, v) => n + (v.body ? v.size : 0), 0)));
      }
      if (d.metrics?.预估积分 != null) param('预估积分', points(d.metrics.预估积分), 's-cost');
    }
  } else if (key === 'share' && first.share_url) {
    param('文件数', first.file_count);
    param('文件大小', size(first.size));
    param('到期时间', first.expires_at || '长期有效');
  } else {
    if (!single) param('共计', total + ' 项');
    if (pending)
      param(
        '处理中',
        d.items.filter(
          (v) => ['queued', 'running', 'submitted', 'unknown'].includes(v.state) || v.outcome === '正在生成中',
        ).length + ' 项',
      );
    if (!single) param('已完成', ok + ' 项');
    if (failed) param('失败', failed + ' 项');
    if (cancelled) param('已取消', cancelled + ' 项');
    if (!single && ok && destinations[key]) param('结果目录', destinations[key]);
  }
  if (d.skipped) param('跳过', d.skipped + ' 项');
  if (d.missing?.length) el(body, 'div', '文件夹缺集 ' + d.missing.join('、'), 'f-alert');
  if (plan && batch.prompt) detail(body, '查看配乐提示词', batch.prompt);
  if (plan && batch.audio_config) {
    const cfg = batch.audio_config;
    const other = [
      cfg.pitch_rate != null ? '音调 ' + cfg.pitch_rate : '',
      cfg.speech_rate != null ? '语速 ' + cfg.speech_rate : '',
      key === 'dub' && cfg.sample_rate ? cfg.sample_rate + ' Hz' : '',
    ].filter(Boolean);
    if (other.length) note(body, other.join(' · '));
  }
  if (plan && key === 'dub' && batch.output_format) note(body, '音频格式 · ' + batch.output_format.toUpperCase());
  if (plan && key === 'watermark' && cfg.watermark_url) {
    const name = cfg.watermark_url
      .split('/')
      .pop()
      .replace(/^vi_AE_[a-f0-9]{32}_/, '');
    try {
      note(body, '水印图片 · ' + decodeURIComponent(name));
    } catch {
      note(body, '水印图片 · ' + name);
    }
  }
  // 单个文件夹只标一次，跨文件夹时每条都标，避免顺序与来源混淆。
  function sourceName(rows) {
    const name = folderLabel(rows[0] || {});
    return name && rows.every((v) => folderLabel(v) === name) ? name : '';
  }
  const common = !clips.length && !featureVideo && total > 1 ? sourceName(d.items) : '';
  if (common) folderNote(body, common);
  function showRow(box, v, i, clip = false, shared = common) {
    const card = el(box, 'article', undefined, featureVideo ? 's-feature' : 's-line');
    if (clip && ordered) el(card, 'span', String(i + 1).padStart(2, '0'), 's-order');
    picture(card, v);
    const info = el(card, 'div', undefined, 's-info');
    const heading = el(info, 'div', undefined, 's-row');
    el(heading, 'strong', title(v) || labels[key] || d.title);
    if (featureVideo) {
      const facts = el(info, 'dl', undefined, 's-facts');
      for (const [label, value] of [
        ['来源文件夹', folderLabel(v)],
        ['结果目录', destinations[key]],
        ['成片时长', duration(v)],
        ['计费用量', v.billable_integral == null ? '' : points(v.billable_integral)],
      ]) {
        if (!value) continue;
        el(facts, 'dt', label);
        el(facts, 'dd', value);
      }
    } else if (!shared && folderLabel(v) && title(v) !== folderLabel(v)) folderNote(info, folderLabel(v));
    const meta = [
      clip || featureVideo ? '' : duration(v),
      size(v.size),
      v.target_language ? d.languages?.[v.target_language] || v.target_language : '',
      v.integral != null && plan && total > 1 ? points(v.integral) : '',
      !featureVideo && v.billable_integral != null ? '计费用量 ' + points(v.billable_integral) : '',
      v.video?.charge?.amount != null
        ? { '-1': '已退款', 0: '预扣', 1: '实扣' }[v.video.charge.state] + ' ' + v.video.charge.amount + ' 积分'
        : '',
      v.state !== 'success' && v.progress?.progress_percent != null ? v.progress.progress_percent + '%' : '',
    ].filter(Boolean);
    if (single && !featureVideo && ok && destinations[key]) meta.push('已存至「' + destinations[key] + '」');
    if (meta.length) note(info, meta.join('  ·  '));
    if (clip && duration(v)) icon(el(card, 'span', duration(v), 's-runtime'), 'time');
    if (v.notes?.length) note(info, v.notes.join(' · '));
    if (v.body?.create_episode) el(info, 'p', '将新建分集', 'f-alert');
    if (v.body?.dubbing_config?.custom_subtitle) note(info, '已指定 SRT 字幕');
    if (v.body?.dubbing_config?.glossaries)
      detail(info, '翻配术语表', v.body.dubbing_config.glossaries.map((g) => g.source + ' → ' + g.target).join('\n'));
    if (key === 'apply-bgm' && !plan && d.bgm && v.state === 'success')
      note(info, '已应用音频 #' + d.bgm.audio_id + ' · 素材 #' + d.bgm.media_id);
    if (v.body?.storyboard_alias) note(info, '输出名称 · ' + v.body.storyboard_alias);
    if (v.share_url) {
      if (d.demo) note(info, '示例未创建真实链接');
      else if (/^https?:\/\//i.test(v.share_url)) {
        const a = el(info, 'a', '打开知盘分享', 's-link');
        a.href = v.share_url;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
      }
    }
    if (v.error || v.failure_reason || v.skip) el(info, 'p', v.error || v.failure_reason || v.skip, 'f-bad');
    if (!clip && !single) {
      const stateName = {
        queued: '排队中',
        submitted: '正在生成中',
        running: '正在生成中',
        unknown: '待核实',
        cancelled: '已取消',
        success: '已完成',
        failed: '失败',
      }[v.state];
      const text = v.skip
        ? '跳过'
        : v.state === 'unknown'
          ? '待核实'
          : v.error
            ? '失败'
            : stateName || v.outcome || (plan ? '待确认' : '');
      if (text && (text !== status || partial))
        badge(
          heading,
          text,
          v.error ? 'bad' : v.skip || plan || v.state === 'cancelled' ? 'wait' : text === '已完成' ? '' : 'busy',
        );
    }
    if (v.batch_id && Number.isInteger(v.index) && ['failed', 'cancelled', 'queued'].includes(v.state)) {
      const cancel = v.state === 'queued';
      button(info, cancel ? '预览取消本组' : '重新询价本组失败项', (b) =>
        request(b, cancel ? '预览取消成片排队项' : '预览重试成片任务', { batch_id: v.batch_id, indexes: [v.index] }),
      );
    }
    if (v.audio) {
      const tracks = el(info, 'div', undefined, 's-tracks');
      note(tracks, v.audio.storyboard_alias || '配套音轨');
      for (const a of v.audio.audios || []) player(tracks, 'audio', a.audio_url);
    }
    if (v.video?.id && !d.demo)
      button(info, '查看成片与音轨', (b) => request(b, '查看项目成片详情', { video_id: v.video.id }));
  }
  paged(body, d.items, (list, rows, offset) => {
    list.className = featureVideo ? 's-feature-wrap' : 's-list';
    rows.forEach((v, i) => {
      if (!v.inputs_view) {
        showRow(list, v, i + offset);
        return;
      }
      const group = el(list, 'div', undefined, 's-group');
      const header = el(group, 'div', undefined, 's-row s-group-head');
      const origin = sourceName(v.inputs_view);
      el(header, 'strong', [total > 1 ? v.title : '', ordered ? '拼接顺序' : '所选视频'].filter(Boolean).join(' · '));
      if (origin) folderNote(header, origin);
      if (total > 1)
        note(group, [v.inputs_view.length + ' 条视频', duration(v), points(v.integral)].filter(Boolean).join('  ·  '));
      const opts = v.body.options || {};
      if (key === 'transcode' && total > 1)
        note(group, [opts.codec, opts.target_bitrate_mbps + ' / ' + opts.max_bitrate_mbps + ' Mbps'].join(' · '));
      if (key === 'watermark' && total > 1)
        note(
          group,
          '不透明度 ' + (opts.watermark_opacity ?? '默认') + ' · ' + (opts.watermark_url || '').split('/').pop(),
        );
      paged(group, v.inputs_view, (box, clips, start) => {
        box.className = 's-clips';
        clips.forEach((clip, n) => showRow(box, clip, n + start, true, origin));
      });
      const outputs = v.body.output_names?.filter(Boolean);
      if (outputs?.length) {
        const row = el(group, 'div', undefined, 's-output');
        el(row, 'span', '输出名称', 's-muted');
        el(row, 'strong', outputs.join('、'));
      }
    });
  });
  if (key === 'apply-bgm') note(body, '只保存音轨设置。导出带配乐的视频需另行合成。');
  const footer = el(body, 'div', undefined, 's-actions');
  if (d.batch_id || d.run_id) detail(footer, '查看操作记录', [d.batch_id, d.run_id].filter(Boolean).join('\n'));
  if (plan) {
    const balance =
      d.metrics?.可用积分 != null
        ? '可用 ' + points(d.metrics.可用积分)
        : d.metrics?.额度
          ? '积分额度' + d.metrics.额度
          : '';
    const scope = '仅执行以上 ' + d.planned + (count ? ' 组' : ' 项') + ' · 1 小时内有效';
    note(footer, [balance, scope].filter(Boolean).join(' · '));
    const replace = d.items.some((v) => v.body?.target?.expected_ref);
    const cancel = button(footer, '取消', (b) => {
      yes.disabled = b.disabled = true;
      feedback.textContent = '本次未提交。';
    });
    const yes = button(
      footer,
      '确认' + ({ share: '分享', upload: '上传', 'watermark-upload': '上传', 'apply-bgm': '保存' }[key] || '生成'),
      (b) => {
        if (replace && !b.dataset.armed) {
          b.dataset.armed = '1';
          b.textContent = '再次确认覆盖';
          return;
        }
        cancel.disabled = true;
        Promise.resolve(request(b, '确认小吱成片操作', { action: d.action, confirm_card: d.confirm_card })).finally(
          () => {
            cancel.disabled = b.disabled;
          },
        );
      },
      'primary',
    );
  } else {
    if (d.retry_upload) button(footer, '预览重试上传', (b) => request(b, '预览成片上传重试', { run_id: d.run_id }));
    if (d.batch_id || d.pending || (d.run_id && d.uncertain))
      button(footer, '查询最新进度', (b) =>
        request(b, '查询成片任务', d.batch_id ? { batch_id: d.batch_id } : { run_id: d.run_id }),
      );
    const open = button(footer, '查看成片目录', (b) => request(b, '查看小吱成片目录', {}), 'primary');
    icon(open, 'folder');
  }
  return true;
}
