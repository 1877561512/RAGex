<template>
  <div class="page">
    <div class="model-page-head">
      <div>
        <h2>模型配置</h2>
        <p class="hint">只展示已保存的模型。问答时使用标记为"使用中"的模型。</p>
      </div>
      <button class="primary" @click="openAdd">添加模型</button>
    </div>

    <div v-if="!configs.length" class="empty-state">
      <p>还没有保存任何模型配置。</p>
      <button class="primary" @click="openAdd">添加第一个模型</button>
    </div>

    <div class="model-list">
      <div v-for="m in configs" :key="m.id" :class="['model-card', { active: m.is_active }]">
        <div class="model-head">
          <div>
            <b>{{ m.name }}</b>
            <span v-if="m.is_active" class="badge ready">使用中</span>
          </div>
          <div class="model-actions">
            <button v-if="!m.is_active" class="link" @click="activate(m)">设为使用</button>
            <button class="link" @click="edit(m)">编辑</button>
            <button class="link danger" @click="remove(m)">删除</button>
          </div>
        </div>
        <div class="model-meta">
          <span>模型 ID：{{ m.model_name }}</span>
          <span>API：{{ m.api_base }}</span>
        </div>
      </div>
    </div>

    <div v-if="showForm" class="modal-mask" @click.self="closeForm">
      <div class="modal">
        <h3>{{ editingId ? '编辑模型' : '添加模型' }}</h3>
        <div class="form-grid">
          <label>配置名称</label>
          <input v-model="form.name" placeholder="例如：Qwen3.8-27B 内网" />

          <label>API 地址</label>
          <input v-model="form.api_base" placeholder="http://内网地址/v1" />

          <label>API 密钥</label>
          <input v-model="form.api_key" type="password" placeholder="sk-..." />

          <label>模型 ID</label>
          <input v-model="form.model_name" list="model-options" placeholder="可手动输入，或点下方按钮获取后选择" />
          <datalist id="model-options">
            <option v-for="name in fetchedModels" :key="name" :value="name" />
          </datalist>
        </div>

        <div class="modal-actions">
          <button class="primary" @click="fetchModels" :disabled="fetching">
            {{ fetching ? '获取中...' : '获取模型列表' }}
          </button>
          <button class="primary" @click="test" :disabled="testing">
            {{ testing ? '测试中...' : '测试连接' }}
          </button>
        </div>

        <p v-if="message" :class="['message', { error: testFailed }]">{{ message }}</p>

        <div class="modal-footer">
          <button class="link" @click="closeForm">取消</button>
          <button class="primary" @click="save" :disabled="saving">{{ saving ? '保存中...' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api'

const configs = ref([])
const fetchedModels = ref([])
const showForm = ref(false)
const editingId = ref(null)
const form = ref({ name: '', api_base: '', api_key: '', model_name: '' })
const message = ref('')
const testFailed = ref(false)
const saving = ref(false)
const testing = ref(false)
const fetching = ref(false)

async function load() {
  configs.value = await api.get('/models/configs')
}
onMounted(load)

function openAdd() {
  editingId.value = null
  form.value = { name: '', api_base: '', api_key: '', model_name: '' }
  fetchedModels.value = []
  message.value = ''
  showForm.value = true
}

function edit(m) {
  editingId.value = m.id
  form.value = { name: m.name, api_base: m.api_base, api_key: m.api_key, model_name: m.model_name }
  fetchedModels.value = []
  message.value = ''
  showForm.value = true
}

function closeForm() {
  showForm.value = false
}

async function save() {
  message.value = ''
  testFailed.value = false
  if (!form.value.name || !form.value.api_base || !form.value.model_name) {
    message.value = '名称、API 地址和模型 ID 不能为空'
    testFailed.value = true
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await api.put(`/models/configs/${editingId.value}`, form.value)
    } else {
      await api.post('/models/configs', form.value)
    }
    closeForm()
    load()
  } catch (e) {
    message.value = e.message
    testFailed.value = true
  } finally {
    saving.value = false
  }
}

async function activate(m) {
  await api.post(`/models/configs/${m.id}/activate`)
  load()
}

async function remove(m) {
  if (!confirm(`确认删除配置「${m.name}」？`)) return
  await api.delete(`/models/configs/${m.id}`)
  load()
}

async function fetchModels() {
  message.value = ''
  testFailed.value = false
  if (!form.value.api_base) {
    message.value = '请先填写 API 地址'
    testFailed.value = true
    return
  }
  fetching.value = true
  try {
    const res = await api.post('/models/fetch', {
      api_base: form.value.api_base,
      api_key: form.value.api_key,
    })
    fetchedModels.value = res.models
    message.value = res.models.length ? `获取到 ${res.models.length} 个模型，请在下拉框选择` : '接口未返回模型'
    testFailed.value = res.models.length === 0
  } catch (e) {
    message.value = e.message
    testFailed.value = true
  } finally {
    fetching.value = false
  }
}

async function test() {
  message.value = ''
  testFailed.value = false
  if (!form.value.model_name) {
    message.value = '请先选择或填写模型 ID'
    testFailed.value = true
    return
  }
  testing.value = true
  try {
    const res = await api.post('/models/test', {
      api_base: form.value.api_base,
      api_key: form.value.api_key,
      model_name: form.value.model_name,
    })
    message.value = `连接成功（${res.seconds} 秒）：${res.reply}`
  } catch (e) {
    message.value = e.message
    testFailed.value = true
  } finally {
    testing.value = false
  }
}
</script>
