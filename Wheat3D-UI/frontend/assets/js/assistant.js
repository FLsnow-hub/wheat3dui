import { $, $$, api, post, page, taskId, icon, dialog, esc, taskURL, fileTitle } from './common.js'

const questions = {
  index: ['我应该从哪里开始？', 'Open3D 在这里做了什么？', '当前任务信息'],
  upload: ['坐标单位怎么选？', '高度轴怎么选？', '上传后下一步做什么？'],
  config: ['当前参数是否合适？', 'SOR 和 Voxel 怎么调？', 'ROR 什么时候更合适？'],
  result: ['解读当前结果', '评估当前处理参数', '为什么点数减少？', '生成分析总结'],
  task: ['当前任务信息', '任务中心怎么用？', '这些任务应该怎么比较？'],
  compare: ['解读多样本对比思路', '横向比较和长势比较有什么区别？', '哪些指标适合比较？'],
  export: ['生成分析总结', 'CSV 里有哪些结果？', '当前任务信息'],
}

let saved, thread
export function openAssistant() {
  const id = taskId()
  if (saved && thread === id && !saved.open) {
    document.body.append(saved)
    saved.showModal()
    $('#w3dAiInput', saved).focus()
    return
  }
  if (saved?.open) return
  thread = id
  const panel = (saved = dialog(
    `<div class="chat-context">${icon('file-box', 17)}<span>${id ? '正在读取样本…' : '未选择任务'}</span></div>
    <div class="messages" role="log" aria-live="polite">
      <div class="chat-welcome">${icon('sparkles', 27)}<h3>有什么想了解的？</h3>
        <p>可以询问点云处理、表型指标和平台操作。</p></div>
      <div class="prompts">${questions[page].map((q) => `<button class="prompt">${esc(q)} ${icon('arrow-up-right', 15)}</button>`).join('')}</div>
    </div>
    <form class="composer">
      <textarea id="w3dAiInput" aria-label="向助手提问" maxlength="3000" placeholder="输入问题…" rows="2"></textarea>
      <button class="icon-btn" aria-label="发送" disabled>${icon('arrow-up', 20)}</button>
    </form>
    <div class="ai-foot">Shift + Enter 换行</div>`,
    'AI 分析助手',
    'assistant',
  ))
  panel.id = 'w3dAiPanel'
  const log = $('.messages', panel),
    form = $('form', panel),
    input = $('textarea', panel),
    send = $('button', form)
  const history = []
  let busy = false
  if (id)
    api(taskURL(id))
      .then(
        (t) =>
          ($('.chat-context span', panel).textContent =
            fileTitle(t) + ' · ' + (t.processedSummary ? '已处理' : '已上传')),
      )
      .catch(() => ($('.chat-context span', panel).textContent = '当前任务不可用'))
  function add(role, text) {
    const row = document.createElement('div')
    row.className = 'bubble ' + role
    row.textContent = text
    log.append(row)
    log.scrollTop = log.scrollHeight
    return row
  }
  function ready() {
    send.disabled = busy || !input.value.trim()
  }
  async function ask(message) {
    if (!message || busy) return
    busy = true
    input.value = ''
    ready()
    add('user', message)
    const pending = add('bot', '正在分析…')
    try {
      const data = await api(
        '/api/assistant/chat',
        post({
          taskId: id || null,
          page: page + '.html',
          message,
          history: history.slice(-8).map(({ role, content }) => ({ role, content: content.slice(0, 1800) })),
        }),
      )
      pending.textContent = data.answer
      $('.ai-foot', panel).textContent =
        { rules: '本地规则', openai: '云端模型', ollama: '本地模型' }[data.provider] || '分析助手'
      history.push({ role: 'user', content: message }, { role: 'assistant', content: data.answer })
    } catch {
      pending.textContent = '服务连接失败，请重试。'
      const retry = document.createElement('button')
      retry.className = 'text-link'
      retry.textContent = '重新发送'
      retry.onclick = () => {
        if (!busy) {
          pending.remove()
          ask(message)
        }
      }
      pending.append(retry)
    } finally {
      busy = false
      ready()
      log.scrollTop = log.scrollHeight
      if (panel.open) input.focus()
    }
  }
  form.onsubmit = (e) => {
    e.preventDefault()
    ask(input.value.trim())
  }
  input.oninput = ready
  input.onkeydown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault()
      ask(input.value.trim())
    }
  }
  $$('.prompt', panel).forEach((b) => (b.onclick = () => ask(b.textContent.trim())))
  if (!matchMedia('(pointer:coarse)').matches) input.focus()
}
