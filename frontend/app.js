const MAX_FILE_SIZE = 10 * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const MASCOT_URL = "./assets/maki-chef.png";
const DEFAULT_HINT =
  "JPEG、PNG、WebP，单张不超过 10MB · Enter 发送 · Shift + Enter 换行";
const API_BASE =
  window.location.port === "8000" || window.location.protocol === "file:"
    ? window.location.protocol === "file:"
      ? "http://localhost:8000"
      : ""
    : "http://localhost:8000";

const chatForm = document.querySelector("#chatForm");
const chatMessages = document.querySelector("#chatMessages");
const messageInput = document.querySelector("#messageInput");
const imageInput = document.querySelector("#imageInput");
const sendButton = document.querySelector("#sendButton");
const uploadButton = document.querySelector(".upload-button");
const selectedPreview = document.querySelector("#selectedPreview");
const previewImage = document.querySelector("#previewImage");
const previewName = document.querySelector("#previewName");
const previewSize = document.querySelector("#previewSize");
const removeImageButton = document.querySelector("#removeImageButton");
const composerHint = document.querySelector("#composerHint");

let selectedFile = null;
let selectedPreviewUrl = null;
let isSending = false;
const history = [];

function formatFileSize(bytes) {
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function setHint(message, isError = false) {
  composerHint.textContent = message;
  composerHint.style.color = isError ? "#b33a2b" : "";
}

function autoResizeInput() {
  const maxHeight = Math.min(
    220,
    Math.max(120, Math.round(window.innerHeight * 0.28))
  );
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(
    messageInput.scrollHeight,
    maxHeight
  )}px`;
  messageInput.style.overflowY =
    messageInput.scrollHeight > maxHeight ? "auto" : "hidden";
}

function clearSelectedImage() {
  selectedFile = null;
  imageInput.value = "";
  selectedPreview.hidden = true;
  previewImage.removeAttribute("src");
  if (selectedPreviewUrl) {
    URL.revokeObjectURL(selectedPreviewUrl);
    selectedPreviewUrl = null;
  }
}

function setSendingState(active) {
  isSending = active;
  sendButton.disabled = active;
  messageInput.disabled = active;
  imageInput.disabled = active;
  uploadButton.classList.toggle("disabled", active);
  sendButton.querySelector("span").textContent = active ? "接收中" : "发送";
}

function renderAssistantMarkdown(element, markdown) {
  if (window.MarkdownRenderer) {
    window.MarkdownRenderer.render(element, markdown);
  } else {
    element.textContent = markdown;
  }
}

function createMessage(role, text, imageUrl = null, extraClass = "") {
  const article = document.createElement("article");
  article.className = `message ${role}-message`;

  if (role === "assistant") {
    const avatar = document.createElement("img");
    avatar.className = "message-avatar";
    avatar.src = MASCOT_URL;
    avatar.alt = "";
    article.append(avatar);
  }

  const content = document.createElement("div");
  content.className = "message-content";

  const name = document.createElement("span");
  name.className = "message-name";
  name.textContent = role === "assistant" ? "Maki Chef" : "你";
  content.append(name);

  if (imageUrl) {
    const image = document.createElement("img");
    image.className = "message-photo";
    image.src = imageUrl;
    image.alt = "用户上传的食材";
    if (imageUrl.startsWith("blob:")) {
      image.addEventListener("load", () => URL.revokeObjectURL(imageUrl), {
        once: true,
      });
    }
    content.append(image);
  }

  const bubble = document.createElement("div");
  bubble.className = `bubble ${extraClass}`.trim();
  if (role === "assistant" && !extraClass.includes("error-bubble")) {
    bubble.classList.add("markdown-body");
    renderAssistantMarkdown(bubble, text);
  } else {
    bubble.textContent = text;
  }
  content.append(bubble);
  article.append(content);
  chatMessages.append(article);
  scrollToBottom();
  return article;
}

function createStreamingMessage() {
  const article = createMessage(
    "assistant",
    "正在查找适合的菜谱…",
    null,
    "streaming-bubble stream-pending"
  );
  return {
    article,
    bubble: article.querySelector(".bubble"),
    answer: "",
    started: false,
    renderFrame: null,
  };
}

function renderStreamMarkdown(streamMessage) {
  streamMessage.renderFrame = null;
  renderAssistantMarkdown(streamMessage.bubble, streamMessage.answer);
  scrollToBottom();
}

function appendStreamText(streamMessage, text) {
  if (!text) return;
  if (!streamMessage.started) {
    streamMessage.started = true;
    streamMessage.bubble.classList.remove("stream-pending");
  }
  streamMessage.answer += text;
  if (streamMessage.renderFrame === null) {
    streamMessage.renderFrame = requestAnimationFrame(() =>
      renderStreamMarkdown(streamMessage)
    );
  }
}

function finishStreamMessage(streamMessage, answer) {
  if (streamMessage.renderFrame !== null) {
    cancelAnimationFrame(streamMessage.renderFrame);
    streamMessage.renderFrame = null;
  }
  streamMessage.answer = answer || streamMessage.answer;
  renderAssistantMarkdown(streamMessage.bubble, streamMessage.answer);
  streamMessage.bubble.classList.remove("streaming-bubble", "stream-pending");
  scrollToBottom();
}

function failStreamMessage(streamMessage, message) {
  if (streamMessage.renderFrame !== null) {
    cancelAnimationFrame(streamMessage.renderFrame);
    streamMessage.renderFrame = null;
  }
  streamMessage.bubble.classList.remove("streaming-bubble", "stream-pending");
  streamMessage.bubble.classList.remove("markdown-body");
  streamMessage.bubble.classList.add("error-bubble");
  streamMessage.bubble.textContent = message;
  scrollToBottom();
}

async function readErrorMessage(response, fallback) {
  try {
    const payload = await response.json();
    return payload.detail || fallback;
  } catch {
    return fallback;
  }
}

async function uploadImage(file) {
  const presignResponse = await fetch(`${API_BASE}/api/oss/presign-upload`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: file.name,
      content_type: file.type,
      file_size: file.size,
    }),
  });

  if (!presignResponse.ok) {
    throw new Error(
      await readErrorMessage(presignResponse, "获取图片上传地址失败")
    );
  }

  const presign = await presignResponse.json();
  const uploadResponse = await fetch(presign.upload_url, {
    method: "PUT",
    headers: presign.headers || { "Content-Type": file.type },
    body: file,
  });

  if (!uploadResponse.ok) {
    throw new Error("图片上传失败，请检查 OSS CORS 配置后重试");
  }

  return presign.object_key;
}

async function askChefStream(message, imageKeys, requestHistory, onDelta) {
  const response = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      image_keys: imageKeys,
      history: requestHistory,
    }),
  });

  if (!response.ok) {
    throw new Error(await readErrorMessage(response, "AI 主厨暂时没有响应"));
  }
  if (!response.body) {
    throw new Error("当前浏览器不支持流式响应");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let answer = "";

  function handleLine(line) {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "delta") {
      answer += event.content || "";
      onDelta(event.content || "");
    } else if (event.type === "done") {
      answer = event.answer || answer;
    } else if (event.type === "error") {
      throw new Error(event.message || "AI 主厨暂时没有响应");
    }
  }

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let newlineIndex = buffer.indexOf("\n");
    while (newlineIndex !== -1) {
      handleLine(buffer.slice(0, newlineIndex));
      buffer = buffer.slice(newlineIndex + 1);
      newlineIndex = buffer.indexOf("\n");
    }
  }

  buffer += decoder.decode();
  if (buffer.trim()) handleLine(buffer);
  if (!answer) throw new Error("AI 主厨没有返回内容，请稍后重试");
  return answer;
}

imageInput.addEventListener("change", () => {
  const file = imageInput.files?.[0];
  if (!file) {
    clearSelectedImage();
    return;
  }
  if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
    clearSelectedImage();
    setHint("只支持 JPEG、PNG 或 WebP 图片。", true);
    return;
  }
  if (file.size > MAX_FILE_SIZE) {
    clearSelectedImage();
    setHint("图片不能超过 10MB，请压缩后重试。", true);
    return;
  }

  clearSelectedImage();
  selectedFile = file;
  selectedPreviewUrl = URL.createObjectURL(file);
  previewImage.src = selectedPreviewUrl;
  previewName.textContent = file.name;
  previewSize.textContent = formatFileSize(file.size);
  selectedPreview.hidden = false;
  setHint("图片已准备好，发送时会先上传到 OSS。");
});

removeImageButton.addEventListener("click", () => {
  clearSelectedImage();
  setHint("已移除图片。");
});

messageInput.addEventListener("input", autoResizeInput);
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (isSending) return;

  const message = messageInput.value.trim();
  const file = selectedFile;
  if (!message && !file) {
    setHint("先写点需求，或者选择一张食材照片。", true);
    messageInput.focus();
    return;
  }

  const requestHistory = history.slice(-20);
  const userHistoryText = message || "请识别这张食材照片并推荐菜谱。";
  const messageImageUrl = file ? URL.createObjectURL(file) : null;
  createMessage("user", userHistoryText, messageImageUrl);
  const streamMessage = createStreamingMessage();

  messageInput.value = "";
  autoResizeInput();
  setSendingState(true);
  setHint(file ? "正在上传食材图片…" : "正在连接主厨…");

  try {
    const imageKeys = file ? [await uploadImage(file)] : [];
    setHint(file ? "图片已上传，正在识别并查找菜谱…" : "正在接收回复…");

    const answer = await askChefStream(
      message,
      imageKeys,
      requestHistory,
      (text) => appendStreamText(streamMessage, text)
    );
    if (!streamMessage.started) appendStreamText(streamMessage, answer);
    finishStreamMessage(streamMessage, answer);

    history.push(
      { role: "user", content: userHistoryText },
      { role: "assistant", content: answer }
    );
    clearSelectedImage();
    setHint(DEFAULT_HINT);
  } catch (error) {
    failStreamMessage(
      streamMessage,
      error instanceof Error
        ? error.message
        : "AI 主厨暂时没有响应，请稍后重试。"
    );
    setHint("本次请求没有完成，请检查配置后重试。", true);
  } finally {
    setSendingState(false);
    messageInput.focus();
  }
});

messageInput.focus();
window.addEventListener("resize", autoResizeInput);
