<template>
  <div class="page profile-page">
    <h2>个人设置</h2>
    <p class="hint">修改自己的账号姓名和密码。修改密码需验证当前密码。</p>

    <section>
      <h3>账号信息</h3>
      <div class="form-grid">
        <label>当前用户名</label>
        <input :value="currentName" disabled />
        <label>新用户名</label>
        <input v-model="username" placeholder="不填则不修改" />
        <label>当前密码</label>
        <input v-model="oldPassword" type="password" placeholder="修改密码时必填" />
        <label>新密码</label>
        <input v-model="newPassword" type="password" placeholder="不填则不修改密码" />
      </div>
      <p v-if="message" :class="['message', { error: failed }]">{{ message }}</p>
      <div class="modal-footer">
        <button class="primary" @click="save" :disabled="saving">{{ saving ? '保存中...' : '保存修改' }}</button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api'

const currentName = ref('')
const username = ref('')
const oldPassword = ref('')
const newPassword = ref('')
const message = ref('')
const failed = ref(false)
const saving = ref(false)

onMounted(async () => {
  try {
    const me = await api.get('/auth/me')
    currentName.value = me.username
  } catch (e) { /* ignore */ }
})

async function save() {
  message.value = ''
  failed.value = false
  saving.value = true
  try {
    const payload = {}
    if (username.value.trim()) payload.username = username.value.trim()
    if (newPassword.value) {
      payload.old_password = oldPassword.value
      payload.new_password = newPassword.value
    }
    if (!Object.keys(payload).length) {
      message.value = '没有需要修改的内容'
      failed.value = true
      return
    }
    const me = await api.put('/auth/me', payload)
    localStorage.setItem('username', me.username)
    currentName.value = me.username
    username.value = ''
    oldPassword.value = ''
    newPassword.value = ''
    message.value = '保存成功'
  } catch (e) {
    message.value = e.message
    failed.value = true
  } finally {
    saving.value = false
  }
}
</script>
