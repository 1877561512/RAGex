<template>
  <div class="page chat-page">
    <h2>知识问答</h2>
    <p class="hint">
      基于已入库的文档提问，答案会标注引用来源。
      当前生成模型：<b>{{ currentModel.model_name }}</b>（{{ currentModel.name }}）
      <router-link to="/models">更换模型</router-link>
    </p>

    <div class="ask-box">
      <textarea v-model="question" placeholder="请输入你的问题，例如：产品的保修政策是什么？" @keydown.ctrl.enter="ask" />
      <button class="primary" @click="ask" :disabled="loading || !question.trim()">
        {{ loading ? '检索中...' : '提问' }}
      </button>
    </div>

    <div v-if="answer" class="answer-card">
      <h3>回答</h3>
      <div class="answer-text">{{ answer }}</div>
      <div v-if="sources.length" class="sources">
        <h4>引用来源</h4>
        <div v-for="(s, i) in sources" :key="i" class="source-item">
          <b>[{{ i + 1 }}] {{ s.filename }}</b>
          <span class="location">{{ s.location }}</span>
          <p>{{ s.content }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api'

const question = ref('')
const answer = ref('')
const sources = ref([])
const loading = ref(false)
const currentModel = ref({ name: '加载中', model_name: '...' })

onMounted(async () => {
  try {
    currentModel.value = await api.get('/chat/current-model')
  } catch (e) { /* ignore */ }
})

async function ask() {
  if (!question.value.trim() || loading.value) return
  loading.value = true
  answer.value = ''
  sources.value = []
  try {
    const data = await api.post('/chat', { question: question.value })
    answer.value = data.answer
    sources.value = data.sources
  } catch (e) {
    answer.value = `出错了：${e.message}`
  } finally {
    loading.value = false
  }
}
</script>
