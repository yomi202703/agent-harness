(() => {
  const seen = new Set();

  function conversationId() {
    const match = location.pathname.match(/\/c\/([^/?#]+)/);
    return match ? match[1] : location.pathname;
  }

  function scan() {
    document.querySelectorAll('[data-message-author-role="user"]').forEach(node => {
      const container = node.closest('[data-message-id]') || node;
      const messageId = container.getAttribute('data-message-id') || '';
      const text = (node.innerText || node.textContent || '').trim();
      if (!text) return;
      const key = `${conversationId()}\n${messageId}\n${text}`;
      if (seen.has(key)) return;
      seen.add(key);
      chrome.runtime.sendMessage({
        type: "self-model-capture",
        payload: {
          at: new Date().toISOString(),
          conversation: conversationId(),
          message_id: messageId,
          title: document.title,
          text
        }
      });
    });
  }

  new MutationObserver(scan).observe(document.documentElement, {childList: true, subtree: true});
  scan();
})();
