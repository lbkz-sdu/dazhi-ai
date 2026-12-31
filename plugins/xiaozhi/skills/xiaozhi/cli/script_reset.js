// 失败卡只请求预览，确认卡只发本卡编号。网页和内嵌卡均不持有 API 令牌。
((root) => {
  const buttons = root.querySelectorAll('[data-reset]');
  const output = root.querySelector('output');
  for (const button of buttons) {
    button.addEventListener('click', async () => {
      if (button.disabled) return;
      buttons.forEach(item => { item.disabled = true; });
      const action = button.dataset.reset;
      const title = {preview: '预览重置剧本', confirm: '确认重置剧本', cancel: '取消重置剧本'}[action];
      const payload = action === 'preview' ? {ai_auto_batch_key: button.dataset.batch} : {[action + '_card']: root.id};
      const prompt = title + ' ' + JSON.stringify(payload);
      try {
        await window.openai.sendFollowUpMessage({prompt, title});
        output.textContent = '已发送「' + title + '」，请在对话中查看结果。';
      } catch {
        output.textContent = '请复制下方完整文字并发回原对话。\n' + prompt;
      }
    });
  }
})(document.currentScript.previousElementSibling);
