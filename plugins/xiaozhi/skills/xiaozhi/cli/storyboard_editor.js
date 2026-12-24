// Only the canonical text is sent to the CLI. Never use innerHTML or include
// a chip's children (especially the remove button) in the saved prompt.
function promptText(parent){
  let text='';
  for(const node of parent.childNodes){
    if(node.nodeType===Node.TEXT_NODE)text+=node.data;
    else if(node.hasAttribute('data-mention'))text+='{{'+node.dataset.mention+'}}';
    else if(node.tagName==='BR'){
      if(node.nextSibling)text+='\n'; // Browsers add a trailing BR in an empty editable.
    }else{
      if(node.previousSibling&&/^(DIV|P)$/.test(node.tagName))text+='\n';
      text+=promptText(node);
    }
  }
  return text;
}

// Keep the popup outside the scrolling editor and the table's clipped border.
// Keep focus in the editor so the captured @query is still the replacement range.
function imageMenu(field,choose,browse){
  const menu=add(root,'div','','choices');
  const categories=add(menu,'div','','choice-kinds');
  categories.setAttribute('role','group');
  categories.setAttribute('aria-label','参考图分类');
  const list=add(menu,'div','','choice-images');
  if(data.can_edit_references){
    const project=add(menu,'button','＋ 从项目图库添加','pick-project');
    project.type='button';
    project.onclick=()=>{
      if(!range)return;
      const at=range.cloneRange();
      close();
      browse(at);
    };
  }
  list.id=field.id+'-images';
  list.setAttribute('role','listbox');
  list.setAttribute('aria-label','选择参考图');
  field.setAttribute('aria-controls',list.id);
  field.setAttribute('aria-autocomplete','list');
  menu.onmousedown=e=>e.preventDefault();
  const kinds=['角色','场景','道具','其他'];
  let groups,active,selected,anchor,range,observer,frame;
  const tabs=kinds.map((kind,index)=>{
    const button=add(categories,'button',kind);
    button.type='button';button.tabIndex=-1;
    button.setAttribute('aria-controls',list.id);
    button.onpointermove=button.onclick=()=>{
      if(!button.disabled&&active!==index)activate(index);
    };
    return button;
  });

  function close(){
    menu.hidden=true;
    range=anchor=null;
    list.replaceChildren();
    field.removeAttribute('aria-activedescendant');
    if(observer){
      observer.disconnect();
      observer=null;
      window.removeEventListener('scroll',schedule,true);
      window.removeEventListener('resize',schedule);
      cancelAnimationFrame(frame);frame=0;
    }
  }
  function place(){
    frame=0;
    if(!anchor)return;
    const mark=anchor.getClientRects()[0];
    const editor=field.getBoundingClientRect();
    const card=root.getBoundingClientRect();
    const top=Math.max(0,card.top)+6,bottom=Math.min(window.innerHeight,card.bottom)-6;
    const left=Math.max(0,card.left)+6,right=Math.min(window.innerWidth,card.right)-6;
    if(!mark||mark.bottom<=Math.max(top,editor.top)||mark.top>=Math.min(bottom,editor.bottom)){
      close();update();return;
    }
    const below=bottom-mark.bottom-5,above=mark.top-top-5;
    const up=below<280&&above>below;
    const height=Math.min(280,up?above:below);
    const width=Math.min(312,right-left);
    const x=Math.max(left,Math.min(mark.left,right-width));
    const y=up?mark.top-5-height:mark.bottom+5;
    Object.assign(menu.style,{width:width+'px',height:height+'px',
      left:(x-card.left)+'px',top:(y-card.top)+'px'});
  }
  function schedule(event){
    if(event?.target instanceof Node&&menu.contains(event.target))return;
    if(!frame)frame=requestAnimationFrame(place);
  }
  function highlight(index,emphasize=true){
    const option=list.children[index];
    if(!option)return;
    list.children[selected]?.removeAttribute('data-highlight');
    list.children[selected]?.setAttribute('aria-selected','false');
    selected=index;
    option.setAttribute('aria-selected','true');
    option.toggleAttribute('data-highlight',emphasize);
    field.setAttribute('aria-activedescendant',option.id);
    const pos=option.offsetTop;
    if(pos<list.scrollTop)list.scrollTop=pos;
    else if(pos+option.offsetHeight>list.scrollTop+list.clientHeight)
      list.scrollTop=pos+option.offsetHeight-list.clientHeight;
  }
  function activate(index,last=false,emphasize=false){
    active=index;
    tabs.forEach((tab,i)=>tab.setAttribute('aria-pressed',String(i===index)));
    list.replaceChildren();
    list.scrollTop=0;
    if(index<0){
      add(list,'p','暂无匹配的参考图');
      return;
    }
    groups[index].forEach((ref,i)=>{
      const option=add(list,'button');
      option.type='button';option.tabIndex=-1;
      option.id=list.id+'-'+index+'-'+i;
      option.title=ref.name;
      option.setAttribute('role','option');
      option.setAttribute('aria-selected','false');
      if(ref.thumb){
        const img=add(option,'img');
        img.src=ref.thumb.src;img.alt='';img.draggable=false;
      }else add(option,'span','', 'choice-placeholder');
      add(option,'span',ref.name,'choice-label');
      option.onpointermove=()=>highlight(i);
      option.onclick=()=>choose(range,ref.name);
    });
    highlight(last?list.childElementCount-1:0,emphasize);
  }
  function show(queryRange,matches){
    range=queryRange;
    anchor=range.cloneRange();
    anchor.setEnd(range.startContainer,range.startOffset+1);
    groups=kinds.map(()=>[]);
    for(const ref of matches){
      const index=kinds.indexOf(ref.kind);
      groups[index<0?3:index].push(ref);
    }
    tabs.forEach((tab,i)=>tab.disabled=!groups[i].length);
    menu.hidden=false;
    place();
    if(menu.hidden)return;
    activate(groups.findIndex(group=>group.length));
    window.addEventListener('scroll',schedule,true);
    window.addEventListener('resize',schedule);
    observer=new ResizeObserver(()=>schedule());
    observer.observe(field);observer.observe(root);
  }
  function onKey(event){
    if(menu.hidden||event.isComposing)return;
    const key=event.key;
    if(key==='Escape'){close();update();event.preventDefault();return}
    if(active<0)return;
    if(key==='Enter'){
      event.preventDefault();list.children[selected].click();return;
    }
    if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(key))return;
    event.preventDefault();
    const step=key==='ArrowUp'||key==='ArrowLeft'?-1:1;
    if((key==='ArrowUp'||key==='ArrowDown')&&list.children[selected+step]){
      highlight(selected+step);
    }else{
      let index=active;
      do{index=(index+step+kinds.length)%kinds.length}while(!groups[index].length);
      activate(index,key==='ArrowUp',true);
    }
  }
  return {menu,close,show,onKey};
}

function bindEditor(item){
  const {field,choices,shot}=item;
  const {menu,close,show,onKey}=imageMenu(field,(range,name)=>{
    replace(range,promptFragment('{{'+name+'}}',choices,true));
  },range=>{
    openLibrary(item,null,ref=>replace(range,imageMention(ref.name,ref,true)),range.toString().slice(1));
  });
  item.menu=menu;
  function dismiss(){
    if(!menu.hidden){close();update()}
  }
  function keepFinalLine(){
    // A terminal newline needs a real line box or Chrome types before it.
    const last=field.lastChild;
    if(last?.nodeType===Node.TEXT_NODE&&last.data.endsWith('\n'))field.append(document.createElement('br'));
  }
  item.reset=()=>{
    close();
    item.value=shot.prompt;
    field.replaceChildren(promptFragment(shot.prompt,choices,true));
    keepFinalLine();
  };
  item.reset();

  // Removed tags leave no text in the saved prompt. A hidden anchor is kept
  // only as long as the surrounding content survives the user's edits.
  item.detach=(slot,name)=>{
    close();
    slot.anchors=[];
    function anchor(){
      const mark=document.createElement('span');
      mark.hidden=true;
      mark.contentEditable='false';
      slot.anchors.push(mark);
      return mark;
    }
    const target='{{'+name+'}}';
    const walker=document.createTreeWalker(field,NodeFilter.SHOW_TEXT);
    const plain=[];
    while(walker.nextNode()){
      const node=walker.currentNode;
      if(!node.parentElement.closest('[data-mention]')&&canonical(node.data).includes(target))plain.push(node);
    }
    for(const node of plain){
      const parts=canonical(node.data).split(target);
      const fragment=document.createDocumentFragment();
      parts.forEach((part,index)=>{
        if(index)fragment.append(anchor());
        if(part)fragment.append(part);
      });
      node.replaceWith(fragment);
    }
    for(const chip of field.querySelectorAll('[data-mention]')){
      if(chip.dataset.mention===name)chip.replaceWith(anchor());
    }
  };
  item.attach=(slot,ref)=>{
    for(const mark of slot.anchors||[]){
      if(field.contains(mark))mark.replaceWith(ref.missing?'{{'+ref.name+'}}':imageMention(ref.name,ref,true));
    }
    slot.anchors=[];
  };
  item.refresh=()=>refresh(false);

  function selectionRange(){
    const selection=window.getSelection();
    if(!selection.rangeCount)return null;
    const range=selection.getRangeAt(0);
    return field.contains(range.commonAncestorContainer)?range.cloneRange():null;
  }
  function replace(range,fragment){
    if(sending||!range||!field.contains(range.commonAncestorContainer))return;
    close();
    field.focus({preventScroll:true});
    range.deleteContents();
    const end=fragment?.nodeType===Node.DOCUMENT_FRAGMENT_NODE?fragment.lastChild:fragment;
    if(end){
      range.insertNode(fragment);
      if(end.nodeType===Node.TEXT_NODE)range.setStart(end,end.length);
      else range.setStartAfter(end);
    }
    range.collapse(true);
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    refresh(false);
  }
  function suggest(){
    close();
    const range=selectionRange();
    if(!range?.collapsed)return;
    let node=range.endContainer,end=range.endOffset;
    if(node.nodeType!==Node.TEXT_NODE){
      node=node.childNodes[end-1];
      if(node?.nodeType!==Node.TEXT_NODE)return;
      end=node.length;
    }
    const before=node.data.slice(0,end);
    const start=before.lastIndexOf('@');
    if(start<0)return;
    const search=before.slice(start+1).toLowerCase();
    if(/[{}\n，。！？、]/u.test(search))return;
    if(/[A-Za-z0-9_.+-]/.test(before[start-1]||'')&&search.includes('.'))return;
    if(!names.some(n=>n.toLowerCase().startsWith(search))&&names.some(n=>search.startsWith(n.toLowerCase())))return;
    range.setStart(node,start);
    const matches=[];
    for(const [name,ref] of choices){
      if(!ref||ref.missing||/[{}\n]/.test(name)||!name.toLowerCase().includes(search))continue;
      matches.push(ref);
    }
    show(range,matches);
  }

  function refresh(showMenu){
    field.normalize();
    keepFinalLine();
    item.value=canonical(promptText(field));
    if(showMenu)suggest();
    update();
  }
  field.oninput=e=>{
    if(e.isComposing)return;
    // Convert a manually typed closing }} without rebuilding the rest of the field.
    if(e.data?.endsWith('}')){
      const range=selectionRange();
      const node=range?.endContainer;
      if(range?.collapsed&&node.nodeType===Node.TEXT_NODE){
        const match=/\{\{([^{}\n]+)\}\}$/u.exec(node.data.slice(0,range.endOffset));
        const ref=match&&choices.get(match[1]);
        if(ref&&!ref.missing){
          range.setStart(node,match.index);
          replace(range,promptFragment(match[0],choices,true));
          return;
        }
      }
    }
    refresh(true);
  };
  field.oncompositionend=()=>refresh(true);
  field.onbeforeinput=e=>{
    if(e.isComposing)return;
    if(e.inputType==='insertParagraph'||e.inputType==='insertLineBreak'){
      e.preventDefault();
      replace(selectionRange(),promptFragment('\n',choices,true));
    }else if(e.inputType.startsWith('format'))e.preventDefault();
  };
  field.onkeydown=onKey;
  field.onblur=dismiss;
  field.onmousedown=e=>{if(e.target.closest('.mention button'))e.preventDefault()};
  field.onclick=e=>{
    dismiss();
    const button=e.target.closest('.mention button');
    if(!button)return;
    const range=document.createRange();
    range.selectNode(button.parentElement);
    replace(range,null);
  };
  field.oncopy=field.oncut=e=>{
    const range=selectionRange();
    if(!range||range.collapsed)return;
    e.preventDefault();
    e.clipboardData.setData('text/plain',promptText(range.cloneContents()));
    if(e.type==='cut')replace(range,null);
  };
  field.ondrop=e=>e.preventDefault();
  field.onpaste=e=>{
    e.preventDefault();
    const text=e.clipboardData.getData('text/plain').replace(/\r\n?/g,'\n');
    if(text)replace(selectionRange(),promptFragment(canonical(text),choices,true));
  };
}
