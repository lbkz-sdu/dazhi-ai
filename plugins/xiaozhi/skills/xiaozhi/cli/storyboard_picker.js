// A saved index identifies an entry in the original shot, not an upload target.
const types={'角色':1,'场景':2,'道具':3};
const library=data.library||[];
const picker=get('[data-library]');
const search=picker.querySelector('input');
const results=picker.querySelector('.results');
const shared=picker.querySelector('.shared');
picker.querySelector('header button').onclick=()=>picker.close();
const caption=ref=>[ref.name,ref.outfit!==ref.name&&ref.outfit,ref.version].filter(Boolean).join(' · ');

function zoom(parent,ref){
  const button=add(parent,'button','','zoom');
  button.type='button';
  button.setAttribute('aria-label','放大 '+caption(ref));
  const img=add(button,'img');
  img.src=ref.thumb.src;img.alt=ref.name;img.loading='lazy';
  button.onclick=()=>{
    const large=pictures.querySelector('[data-large="'+ref.number+'"]');
    get('dialog img').src=(large||ref.thumb).src;
    get('dialog img').alt=caption(ref);
    get('dialog b').textContent=ref.kind+' · '+caption(ref);
    dialog.showModal();
  };
}

function referenceChanges(item){
  return item.slots.flatMap(({current,original},index)=>{
    if(!current||!types[current.kind])return [];
    if(current===original)return [{reference_index:index+1}];
    return [{library_type:types[current.kind],asset_id:current.key[0],media_id:current.key[1],name:current.name}];
  });
}

function resetReferences(item){
  item.slots=item.shot.refs.map(ref=>({kind:ref.kind,original:ref,current:ref}));
  item.refsChanged=false;
  item.removedUploads=[];
  bindings(item);
  showRefs(item);
}

function changeReference(item,slot,ref){
  if(sending)return;
  if(!ref){
    // Keep DOM anchors for removed mentions. Edits between removal and selection survive.
    slot.clean=!changed().length;
    slot.removed=slot.current;
    const name=slot.current.name;
    slot.current=null;
    if(!item.slots.some(s=>s.current?.name===name))item.detach(slot,name);
    if(!slot.original&&!slot.anchors?.length)item.slots.splice(item.slots.indexOf(slot),1);
  }else{
    if(!item.slots.includes(slot))item.slots.push(slot);
    slot.current=ref;
    item.attach(slot,ref);
  }
  item.refsChanged=item.slots.some(s=>s.kind!=='上传'&&s.current!==s.original);
  item.removedUploads=item.slots.filter(s=>s.kind==='上传'&&!s.current).map(s=>s.original.file_key);
  bindings(item);
  showRefs(item,slot);
  item.refresh();
  if(!ref)slot.removedPrompt=item.value;
}

function showRefs(item,focus){
  const {shot,cell,slots}=item;
  if(!cell)return;
  const offsets=new Map(Array.from(cell.querySelectorAll('.images'),el=>[el.parentNode.dataset.kind,el.scrollLeft]));
  cell.replaceChildren();
  const editable=data.can_edit_references&&!shot.note;
  for(const kind of ['角色','道具','场景','上传']){
    const group=slots.filter(s=>s.kind===kind);
    const mutable=editable&&kind!=='上传';
    if(!mutable&&!group.length)continue;
    const section=add(cell,'section','','ref-group');
    section.dataset.kind=kind;
    const heading=add(section,'div','','group-title');
    add(heading,'b',kind);
    const images=add(section,'div','','images');
    function choose(parent,slot,text){
      const button=add(parent,'button',text,'add-image');
      button.type='button';
      button.setAttribute('aria-label',slot?'重新选择'+kind+'图片':'添加'+kind+'图片');
      button.onclick=()=>openLibrary(item,slot||{kind,original:null,current:null});
    }
    if(mutable){
      choose(heading,null,'＋ 添加');
      if(!group.length)choose(add(images,'figure'),{kind,original:null,current:null},'＋ 选图');
    }
    for(const slot of group){
      const ref=slot.current;
      const fig=add(images,'figure');
      if(!ref){
        if(kind==='上传'){
          const restore=add(fig,'button','撤销移除','btn');
          restore.type='button';
          restore.disabled=slots.some(s=>s.current?.name===slot.original.name);
          restore.onclick=()=>changeReference(item,slot,slot.original);
        }else choose(fig,slot,'＋ 选图');
        add(fig,'figcaption',caption(slot.removed),'removed');
        continue;
      }
      if(ref.thumb)zoom(fig,ref);
      else add(fig,'p',ref.missing||'暂无预览','no-preview');
      const removable=kind==='上传'&&ref.removable&&ref.file_key&&data.supports_reference_upload
        &&!shot.note&&data.can_upload_reference;
      if(removable||mutable&&!ref.locked){
        const remove=add(fig,'button','×','remove-image');
        remove.type='button';
        remove.title='从本镜移除 '+caption(ref);
        remove.setAttribute('aria-label',remove.title);
        remove.onclick=()=>changeReference(item,slot,null);
      }
      add(fig,'figcaption',caption(ref)).title=caption(ref);
    }
    if(group.length>1){
      const nav=add(section,'div','',group.length===2?'image-nav pair':'image-nav');
      const prev=add(nav,'button','‹');
      add(nav,'span',group.length+' 张');
      const next=add(nav,'button','›');
      prev.type=next.type='button';
      prev.setAttribute('aria-label','上一张'+kind+'图');
      next.setAttribute('aria-label','下一张'+kind+'图');
      const step=()=>images.children[1].offsetLeft-images.children[0].offsetLeft;
      prev.onclick=()=>images.scrollLeft=images.scrollLeft<1?images.scrollWidth:images.scrollLeft-step();
      next.onclick=()=>images.scrollLeft=images.scrollLeft+images.clientWidth>=images.scrollWidth-1?0:images.scrollLeft+step();
      images.scrollLeft=offsets.get(kind)||0;
      const index=group.indexOf(focus);
      if(index>=0){
        const left=index*step();
        const right=left+images.children[index].offsetWidth;
        if(left<images.scrollLeft)images.scrollLeft=left;
        else if(right>images.scrollLeft+images.clientWidth)images.scrollLeft=right-images.clientWidth;
      }
    }
  }
  if(!shot.note&&data.can_upload_reference){
    const local=add(cell,'button','＋ 添加本地图片','btn local-image');
    local.type='button';
    local.onclick=()=>openLocalUpload(item);
  }
}

function openLocalUpload(item){
  if(sending)return;
  const modal=get('[data-local-upload]');
  const input=modal.querySelector('input');
  const confirm=modal.querySelector('[data-local-confirm]');
  const alert=modal.querySelector('[role=alert]');
  const changes=collectChanges();
  const ready=data.supports_reference_upload&&data.can_upload_reference;
  const {shot}=item;
  modal.querySelector('[data-local-scope]').textContent=ready
    ?'选择文件后，图片只会添加到分镜「'+shot.name+'」，保留已有参考图，不更换项目共享图。'
    :'添加本镜图片需更新 Open。更新后请重新查询分镜。';
  modal.querySelector('[data-local-edits]').textContent=ready&&changes.length
    ?'本卡有 '+changes.length+' 个分镜尚未保存，选图后会一并保存这些修改。':'';
  input.closest('label').hidden=confirm.hidden=!ready;
  input.value='';
  function validate(){
    const name=input.value.trim();
    let error='';
    if(changes.length&&save.disabled)error='请先核对未保存的修改，确认本卡可以保存后再添加。';
    else if([...name].length>64||/[{}@/\\\u0000-\u001f\u007f]|<<|>>|\[\[|\]\]/u.test(name))
      error='名称最多 64 个字，请勿输入文件路径、控制字符或引用标记。';
    else if(name&&item.slots.some(s=>s.current?.name===name))error='本镜已有同名图片，请换一个名称。';
    alert.textContent=ready?error:'';
    confirm.disabled=!ready||!!error;
  }
  validate();
  input.oninput=validate;
  modal.querySelector('[data-local-cancel]').onclick=()=>modal.close();
  confirm.onclick=()=>{
    validate();
    if(confirm.disabled||sending)return;
    const body={shot_id:shot.id,revision:shot.revision};
    if(input.value.trim())body.name=input.value.trim();
    if(changes.length)body.changes=changes;
    modal.close();
    submitEdits('添加本镜参考图',body,'请在本机窗口选择图片，保存结果请看对话中的新卡片。');
  };
  modal.showModal();
}

function openLibrary(item,slot,insert,query=''){
  if(sending)return;
  const {kind,original}=slot||{};
  picker.querySelector('h3').textContent=insert?'从项目图库添加并引用':'选择'+kind+'图';
  search.value=query;
  search.placeholder=insert?'搜索角色、场景或道具':kind==='角色'?'搜索角色或造型':'搜索'+kind+'名称';
  const selected=item.slots.map(s=>s.current).filter(Boolean);
  function disabledReason(ref){
    if(selected.some(s=>s.kind!=='上传'&&s.key[1]&&s.key[1]===ref.key[1]))return '本镜已选';
    if(selected.some(s=>s.name===ref.name))return '本镜已有同名引用';
    return '';
  }
  const restore=picker.querySelector('[data-restore]');
  restore.hidden=!original;
  if(original){
    restore.disabled=!!disabledReason(original);
    restore.onclick=()=>{picker.close();changeReference(item,slot,original)};
  }
  shared.replaceChildren();
  if(original&&['storyboard','asset'].includes(data.reference_mode)&&Number.isInteger(original.reference_index)&&original.reference_index>0){
    const button=add(shared,'button','上传项目共享图','btn');
    button.type='button';
    button.disabled=!slot.clean||item.value!==slot.removedPrompt||changed().some(i=>i!==item)
      ||item.slots.some(s=>s!==slot&&s.current!==s.original);
    const scope=data.reference_mode==='asset'?'已编辑的分镜可能保留旧图，上传后会重新查询本集。':'跨集同步至所有使用同一造型、场景或道具的分镜。';
    add(shared,'p','替换项目中的「'+caption(original)+'」。'+scope);
    if(button.disabled)add(shared,'p','有未保存的修改，请先保存或取消，再移除原图进行上传。','warning');
    button.onclick=async()=>{
      if(button.disabled||sending)return;
      picker.close();
      changeReference(item,slot,original);
      if(changed().length)return;
      sending=true;
      episode.disabled=get('table').inert=true;
      await send('更换分镜参考图',{
        shot_id:item.shot.id,revision:item.shot.revision,reference_index:original.reference_index
      },'已请求为「'+caption(original)+'」上传共享图，请在本机窗口选择图片。');
      episode.disabled=get('table').inert=false;
      sending=false;
    };
  }
  function render(){
    results.replaceChildren();
    results.scrollTop=0;
    const query=search.value.trim().toLowerCase();
    const matches=library.filter(r=>(insert||r.kind===kind)&&[r.kind,r.name,r.subject,r.label].join(' ').toLowerCase().includes(query));
    const error=insert?Object.values(data.library_errors||{}).join(' '):data.library_errors?.[kind];
    if(error)add(results,'p',error,'warning');
    if(!matches.length&&!error)add(results,'p',query?'未找到匹配的图片。':'项目中暂无可选的'+(kind||'参考')+'图。','empty');
    const grid=add(results,'div','','gallery');
    let offset=0;
    const more=add(results,'button','查看更多','btn');
    more.type='button';
    more.onclick=()=>{
      for(const ref of matches.slice(offset,offset+12)){
        const tile=add(grid,'figure');
        if(ref.thumb)zoom(tile,ref);
        else add(tile,'p','暂无预览','no-preview');
        add(tile,'figcaption',insert?ref.kind+' · '+ref.name:ref.name);
        if(ref.version)add(tile,'small',ref.version);
        const reason=disabledReason(ref);
        const select=add(tile,'button',reason||'选用','btn');
        select.type='button';
        select.disabled=!!reason;
        select.setAttribute('aria-label',(reason||'选用')+' '+caption(ref));
        select.onclick=()=>{
          picker.close();
          changeReference(item,slot||{kind:ref.kind,original:null,current:null},original&&sameImage(original,ref)?original:ref);
          if(insert)insert(ref);
        };
      }
      offset+=12;
      more.hidden=offset>=matches.length;
    };
    more.onclick();
  }
  search.oninput=render;
  render();
  picker.showModal();
  search.focus();
}
