// Display only resolved references. The stored name lives separately from the
// visible label, image and remove button, so repeated names round-trip exactly.
const token=/\{\{([^{}\n]+)\}\}/gu;

function imageMention(name,ref,editable){
  const chip=document.createElement('span');
  chip.className='mention';
  chip.contentEditable='false';
  chip.dataset.mention=name;
  chip.title=ref.kind?ref.kind+' · '+name:name;
  if(ref.thumb){
    const img=document.createElement('img');
    img.src=ref.thumb.src;
    img.alt='';
    img.draggable=false;
    chip.append(img);
  }
  const label=document.createElement('span');
  label.textContent=name;
  chip.append(label);
  if(editable){
    const button=document.createElement('button');
    button.type='button';
    button.setAttribute('aria-label','移除引用 '+name);
    button.title='移除此处引用';
    button.textContent='×';
    chip.append(button);
  }
  return chip;
}

function promptFragment(text,choices,editable=false){
  const fragment=document.createDocumentFragment();
  let offset=0;
  for(const match of text.matchAll(token)){
    const ref=choices.get(match[1]);
    if(!ref||ref.missing)continue;
    if(match.index>offset)fragment.append(text.slice(offset,match.index));
    fragment.append(imageMention(match[1],ref,editable));
    offset=match.index+match[0].length;
  }
  if(offset<text.length)fragment.append(text.slice(offset));
  return fragment;
}
