<template>
  <div class="page">
    <h2>文档管理</h2>
    <p class="hint">支持 Word、Excel、文本。上传后自动用 bge-small 编码构建知识库；同名文件将覆盖旧版本。</p>

    <div class="stats">
      <div class="stat"><b>{{ stats.total || 0 }}</b><span>文档总数</span></div>
      <div class="stat"><b>{{ stats.ready || 0 }}</b><span>已入库</span></div>
      <div class="stat"><b>{{ stats.processing || 0 }}</b><span>处理中</span></div>
      <div class="stat"><b>{{ stats.failed || 0 }}</b><span>失败</span></div>
      <div class="stat"><b>{{ stats.chunks || 0 }}</b><span>知识分块</span></div>
    </div>

    <section v-if="stats.formats && stats.formats.length" class="viz">
      <h3>知识库概览</h3>
      <div class="bar-row">
        <span>入库进度</span>
        <div class="bar">
          <div class="bar-fill" :style="{ width: readyPercent + '%' }"></div>
        </div>
        <b>{{ readyPercent }}%</b>
      </div>
      <div class="format-list">
        <span class="format-item" v-for="f in stats.formats" :key="f.name">
          {{ f.name }} <b>{{ f.count }}</b> 份
        </span>
      </div>
      <p class="embed-note">嵌入模型：bge-small-zh-v1.5（512 维）· 本地 CPU 计算</p>
    </section>

    <div class="upload-box"
         @dragover.prevent="dragover = true"
         @dragleave.prevent="dragover = false"
         @drop.prevent="onDrop">
      <input type="file" ref="fileInput" multiple accept=".docx,.doc,.xlsx,.xls,.txt,.md" @change="onSelect" />
      <p>{{ dragover ? '松开鼠标上传' : '拖拽文件到此处，或点击选择文件' }}</p>
    </div>
    <p v-if="message" class="message">{{ message }}</p>

    <table class="doc-table">
      <thead>
        <tr><th>文件名</th><th>格式</th><th>上传人</th><th>上传时间</th><th>状态</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="doc in docs" :key="doc.id">
          <td>{{ doc.filename }}</td>
          <td>{{ doc.format }}</td>
          <td>{{ doc.uploader_name || '未知用户' }}</td>
          <td>{{ formatTime(doc.created_at) }}</td>
          <td>
            <span :class="['badge', doc.status]">{{ statusText(doc.status) }}</span>
            <span v-if="doc.error_message" class="error-tip" :title="doc.error_message">!</span>
          </td>
          <td>
            <button class="link" @click="download(doc)">下载</button>
            <button class="link" @click="reprocess(doc)">重处理</button>
            <button class="link danger" @click="remove(doc)">删除</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import api from '../api'

const docs = ref([])
const stats = ref({})
const message = ref('')
const dragover = ref(false)
const fileInput = ref(null)

const readyPercent = computed(() => {
  const s = stats.value
  return s.total ? Math.round((s.ready || 0) / s.total * 100) : 0
})

async function load() {
  docs.value = await api.get('/documents')
  stats.value = await api.get('/documents/stats')
}
onMounted(load)

async function upload(files) {
  message.value = ''
  for (const file of files) {
    const form = new FormData()
    form.append('file', file)
    try {
      await api.post('/documents/upload', form)
      message.value = `已提交 ${file.name}，正在后台解析入库。`
    } catch (e) {
      message.value = `${file.name}: ${e.message}`
    }
  }
  for (const delay of [800, 2500, 5000, 9000]) setTimeout(load, delay)
}

function onSelect(e) {
  upload(Array.from(e.target.files))
  e.target.value = ''
}
function onDrop(e) {
  dragover.value = false
  upload(Array.from(e.dataTransfer.files))
}
function statusText(s) {
  return { processing: '处理中', ready: '已入库', failed: '失败' }[s] || s
}
function formatTime(t) {
  return t ? new Date(t).toLocaleString('zh-CN') : ''
}
async function remove(doc) {
  if (!confirm(`确认删除「${doc.filename}」？`)) return
  try { await api.delete(`/documents/${doc.id}`); load() } catch (e) { message.value = e.message }
}
async function reprocess(doc) {
  try { await api.post(`/documents/${doc.id}/reprocess`); message.value = '已重新排队处理'; [1000, 3000, 6000].forEach(d => setTimeout(load, d)) } catch (e) { message.value = e.message }
}
async function download(doc) {
  try {
    const blob = await api.get(`/documents/${doc.id}/download`, { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = doc.filename
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    message.value = e.message
  }
}
</script>
