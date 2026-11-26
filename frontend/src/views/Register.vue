<template>
  <div class="login-page">
    <form class="login-card" @submit.prevent="submit">
      <h1>注册账号</h1>
      <p class="subtitle">注册后即可上传文档和使用知识问答</p>
      <label>用户名</label>
      <input v-model="username" required autocomplete="username" />
      <label>密码</label>
      <input v-model="password" type="password" required autocomplete="new-password" />
      <label>确认密码</label>
      <input v-model="confirm" type="password" required autocomplete="new-password" />
      <p v-if="error" class="error">{{ error }}</p>
      <button class="primary" type="submit" :disabled="loading">{{ loading ? '注册中...' : '注册' }}</button>
      <p class="switch">已有账号？<router-link to="/login">返回登录</router-link></p>
    </form>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { resetRoleCheck } from '../router'
import api from '../api'

const router = useRouter()
const username = ref('')
const password = ref('')
const confirm = ref('')
const error = ref('')
const loading = ref(false)

async function submit() {
  error.value = ''
  if (password.value !== confirm.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    // 先清掉可能存在的旧登录态（例如之前用 admin 登录过）
    localStorage.removeItem('token')
    localStorage.removeItem('role')
    localStorage.removeItem('username')
    const data = await api.post('/auth/register', {
      username: username.value,
      password: password.value,
    })
    // 必须先用新 token 覆盖，否则 /auth/me 会用旧 token 返回旧用户信息
    localStorage.setItem('token', data.access_token)
    const me = await api.get('/auth/me')
    localStorage.setItem('role', me.role)
    localStorage.setItem('username', me.username)
    resetRoleCheck()
    router.push('/')
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>
