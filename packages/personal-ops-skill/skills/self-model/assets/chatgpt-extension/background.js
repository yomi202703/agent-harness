importScripts("config.js");

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || message.type !== "self-model-capture") return false;
  fetch("http://127.0.0.1:17836/capture", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${SELF_MODEL_TOKEN}`
    },
    body: JSON.stringify(message.payload)
  })
    .then(response => response.json().then(body => ({ok: response.ok, body})))
    .then(result => sendResponse(result))
    .catch(error => sendResponse({ok: false, error: String(error)}));
  return true;
});
