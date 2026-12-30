// 每张卡只回传一次选择。浏览器无法发送时，保留用户可复制的完整回传文字。
((root) => {
  const buttons = root.querySelectorAll('[data-action]');
  const output = root.querySelector('output');
  for (const button of buttons) {
    button.addEventListener('click', async () => {
      if (button.disabled) return;
      buttons.forEach(item => { item.disabled = true; });
      const confirm = button.dataset.action === 'confirm';
      const title = confirm ? '确认创建分镜集数' : '取消创建分镜集数';
      const prompt = title + ' ' + JSON.stringify({
        episode_number: Number(root.dataset.episode),
        [confirm ? 'confirm_card' : 'cancel_card']: root.id
      });
      try {
        await window.openai.sendFollowUpMessage({prompt, title});
        output.textContent = confirm ? '已发送创建请求，请在对话中查看结果。' : '已选择暂不创建。';
      } catch {
        output.textContent = '请复制下方完整文字并发回原对话。\n' + prompt;
      }
    });
  }
})(document.currentScript.previousElementSibling);
