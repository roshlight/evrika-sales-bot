<script setup>
import { computed, ref, watch } from 'vue'
import {
  BarChart3, Bot, ChevronRight, CircleAlert, ClipboardList, Code2, FlaskConical, KeyRound, LayoutGrid,
  LogOut, MessageCircle, Pause, Pencil, Play, Plus, Search, ShieldCheck, Square, Timer, X,
} from '@lucide/vue'
import AccessPanel from './AccessPanel.vue'
import ApplicationsPanel from './ApplicationsPanel.vue'
import DeveloperPanel from './DeveloperPanel.vue'
import ExperimentForm from './ExperimentForm.vue'
import ExperimentResults from './ExperimentResults.vue'
import { date, modeLabels, number, statusLabels } from './display.js'
import { accessRoles } from './accessRoles.js'

const navigation = [
  { id: 'experiments', label: 'Эксперименты', icon: FlaskConical, roles: ['admin', 'viewer'] },
  { id: 'metrics', label: 'Метрики', icon: BarChart3, roles: ['admin', 'viewer'] },
  { id: 'applications', label: 'Заявки', icon: ClipboardList, roles: ['admin', 'operator'] },
  { id: 'telegram', label: 'Telegram', icon: MessageCircle, roles: ['admin'] },
  { id: 'developer', label: 'Разработчик', icon: Code2, roles: ['admin', 'developer'] },
  { id: 'access', label: 'Доступ', icon: ShieldCheck, roles: ['admin'] },
]
const templates = [
  {
    id: 'seller', name: 'ИИ против менеджера', icon: Bot, color: 'blue',
    description: 'Сравните долю ответов и подтверждённых продаж при двух способах обработки.',
    hypothesis: 'ИИ отвечает большей доле участников за меньшее время.',
    variants: [
      { id: 'a', name: 'ИИ-ассистент', mode: 'ai', weight: 50, delay_seconds: 0 },
      { id: 'b', name: 'Менеджер', mode: 'human', weight: 50, delay_seconds: 0 },
    ],
    metrics: ['reply_rate', 'reply_within_1m', 'reply_within_5m', 'conversion_rate', 'p50_response_seconds', 'p90_response_seconds'],
    primary_metric: 'reply_rate',
  },
  {
    id: 'delay', name: 'Время до ответа', icon: Timer, color: 'green',
    description: 'Сравните ответ без дополнительной задержки и обработку через 30 секунд.',
    hypothesis: 'Дополнительная задержка изменит долю участников, получивших ответ за минуту.',
    variants: [
      { id: 'a', name: 'Сразу', mode: 'ai', weight: 50, delay_seconds: 0 },
      { id: 'b', name: 'Через 30 секунд', mode: 'ai', weight: 50, delay_seconds: 30 },
    ],
    metrics: ['reply_within_1m', 'reply_within_5m', 'reply_rate', 'conversion_rate', 'p50_response_seconds', 'p90_response_seconds'],
    primary_metric: 'reply_within_1m',
  },
  {
    id: 'manager', name: 'Скорость менеджера', icon: MessageCircle, color: 'violet',
    description: 'Проверьте, как задержка уведомления влияет на время первого ответа менеджера.',
    hypothesis: 'При мгновенном уведомлении больше участников получат ответ за пять минут.',
    variants: [
      { id: 'a', name: 'Уведомление сразу', mode: 'human', weight: 50, delay_seconds: 0 },
      { id: 'b', name: 'Уведомление через 2 минуты', mode: 'human', weight: 50, delay_seconds: 120 },
    ],
    metrics: ['reply_within_5m', 'reply_rate', 'p50_response_seconds', 'p90_response_seconds', 'conversion_rate'],
    primary_metric: 'reply_within_5m',
  },
]
const filters = [
  { id: 'all', label: 'Все' },
  { id: 'running', label: 'Активные' },
  { id: 'draft', label: 'Черновики' },
  { id: 'paused', label: 'На паузе' },
  { id: 'completed', label: 'Завершённые' },
]
const page = ref('experiments')
const selectedId = ref(null)
const experiments = ref([])
const metrics = ref([])
const filter = ref('all')
const search = ref('')
const form = ref(null)
const formError = ref('')
const error = ref('')
const statusMessage = ref('')
const loading = ref(true)
const busy = ref(false)
const confirming = ref(false)
const results = ref(null)
const resultsLoading = ref(false)
const dataSource = ref('live')
const session = ref(null)
const accessToken = ref('')
const enteredToken = ref('')
const signingIn = ref(false)
const loginError = ref('')
const accessEntries = ref([])
const accessLoading = ref(false)
const issued = ref(null)
let sessionVersion = 0
let resultsRequest = 0

const isAdmin = computed(() => session.value?.role === 'admin')
const navigationItems = computed(() => navigation.filter((item) => item.roles.includes(session.value?.role)))
const activePage = computed(() => navigation.find((item) => item.id === page.value))
const allowed = (id) => navigationItems.value.some((item) => item.id === id)
const selected = computed(() => experiments.value.find((test) => test.id === selectedId.value))
const activeExperiment = computed(() => experiments.value.find((test) => test.status === 'running'))
const visibleExperiments = computed(() => {
  const query = search.value.toLocaleLowerCase('ru').trim()
  return experiments.value.filter((test) => {
    const matchesStatus = filter.value === 'all' || test.status === filter.value
    const matchesQuery = !query || test.name.toLocaleLowerCase('ru').includes(query)
    return matchesStatus && matchesQuery
  })
})

async function request(path, { method = 'GET', body } = {}) {
  const version = sessionVersion
  const headers = { Accept: 'application/json' }
  if (accessToken.value) headers.Authorization = `Bearer ${accessToken.value}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch('/api' + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  const payload = await response.json().catch(() => null)
  if (version !== sessionVersion) throw new DOMException('Сеанс завершён', 'AbortError')
  if (!response.ok) {
    if (response.status === 401) {
      if (session.value) {
        signOut('Сеанс завершён. Введите действующий код доступа.')
        throw new DOMException('Сеанс завершён', 'AbortError')
      }
      throw new Error('Код недействителен или доступ был отозван.')
    }
    const detail = payload?.detail
    const message = typeof detail === 'string' ? detail : detail?.map?.(({ msg }) => msg).join('. ')
    throw Object.assign(new Error(message || `Ошибка сервера (${response.status})`), { status: response.status })
  }
  return payload
}

function messageOf(cause) {
  return cause instanceof TypeError ? 'Не удалось подключиться к серверу. Проверьте, запущен ли Python API.' : cause.message
}

async function loadOverview() {
  loading.value = true
  error.value = ''
  try {
    const [availableMetrics, savedExperiments] = await Promise.all([request('/metrics'), request('/experiments')])
    metrics.value = availableMetrics
    experiments.value = savedExperiments
  } catch (cause) {
    if (cause.name !== 'AbortError') error.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}

async function loadResults() {
  const sequence = ++resultsRequest
  if (!session.value || !selectedId.value) {
    results.value = null
    resultsLoading.value = false
    return
  }
  resultsLoading.value = true
  try {
    const data = await request(`/experiments/${selectedId.value}/results?data=${dataSource.value}`)
    if (sequence === resultsRequest) results.value = data
  } catch (cause) {
    if (sequence === resultsRequest && cause.name !== 'AbortError') {
      results.value = null
      error.value = messageOf(cause)
    }
  } finally {
    if (sequence === resultsRequest) resultsLoading.value = false
  }
}

watch([selectedId, dataSource], () => {
  results.value = null
  loadResults()
})

function navigate(next) {
  if (!allowed(next)) return
  issued.value = null
  page.value = next
  selectedId.value = null
  statusMessage.value = ''
  confirming.value = false
  error.value = ''
  if (next === 'access') loadAccess()
}

function openTest(test, source = 'live') {
  if (!allowed('experiments')) return
  issued.value = null
  page.value = 'experiments'
  dataSource.value = source
  selectedId.value = test.id
  confirming.value = false
  statusMessage.value = ''
}

function newTest(template = null) {
  if (template) {
    const { name, hypothesis, variants, metrics: ids, primary_metric } = template
    const available = ids.filter((id) => metrics.value.some((metric) => metric.id === id))
    form.value = { name, hypothesis, variants, metrics: available, primary_metric: available.includes(primary_metric) ? primary_metric : available[0] }
  } else {
    form.value = {
      name: '', hypothesis: '',
      variants: [
        { id: 'a', name: 'Контроль', weight: 50, delay_seconds: 0, mode: 'ai' },
        { id: 'b', name: 'Тест', weight: 50, delay_seconds: 0, mode: 'ai' },
      ],
      metrics: ['reply_rate', 'mean_response_seconds'],
      primary_metric: 'reply_rate',
    }
  }
  formError.value = ''
}

function editTest() {
  formError.value = ''
  form.value = selected.value
}

async function saveTest(payload) {
  const editId = form.value?.id
  busy.value = true
  formError.value = ''
  try {
    const test = await request(editId ? `/experiments/${editId}` : '/experiments', {
      method: editId ? 'PUT' : 'POST',
      body: payload,
    })
    if (editId) {
      experiments.value = experiments.value.map((row) => row.id === test.id ? test : row)
    } else {
      experiments.value = [test, ...experiments.value]
    }
    form.value = null
    openTest(test)
    statusMessage.value = editId ? 'Настройки сохранены.' : 'Черновик создан.'
  } catch (cause) {
    if (cause.name !== 'AbortError') formError.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

async function mutateTest(operation) {
  error.value = ''
  statusMessage.value = ''
  busy.value = true
  try {
    await operation()
  } catch (cause) {
    if (cause.name !== 'AbortError') error.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

function setStatus(status) {
  const id = selected.value.id
  confirming.value = false
  return mutateTest(async () => {
    const test = await request(`/experiments/${id}/status`, { method: 'POST', body: { status } })
    experiments.value = experiments.value.map((row) => row.id === id ? test : row)
    statusMessage.value = { running: 'Эксперимент запущен.', paused: 'Эксперимент на паузе.', completed: 'Эксперимент завершён.' }[status]
    if (selectedId.value === id) await loadResults()
  })
}

function simulate(count) {
  const id = selected.value.id
  return mutateTest(async () => {
    const generated = await request(`/experiments/${id}/simulate`, { method: 'POST', body: { count } })
    statusMessage.value = `Добавлено демо-участников · ${number(generated.created)}`
    if (selectedId.value === id) await loadResults()
  })
}

function saveOperatorEvent(event, payload) {
  const id = selected.value.id
  return mutateTest(async () => {
    const result = await request(`/experiments/${id}/${event}`, { method: 'POST', body: payload })
    statusMessage.value = result.recorded ? 'Событие записано.' : 'Это событие уже было записано.'
    if (selectedId.value === id) await loadResults()
  })
}

function signOut(message = '') {
  sessionVersion += 1
  accessToken.value = ''
  enteredToken.value = ''
  session.value = null
  page.value = 'experiments'
  selectedId.value = null
  dataSource.value = 'live'
  filter.value = 'all'
  search.value = ''
  confirming.value = false
  experiments.value = []
  metrics.value = []
  accessEntries.value = []
  issued.value = null
  results.value = null
  form.value = null
  busy.value = false
  loading.value = false
  accessLoading.value = false
  resultsLoading.value = false
  error.value = ''
  statusMessage.value = ''
  loginError.value = message
}

async function signIn() {
  const token = enteredToken.value.trim()
  if (!token || signingIn.value) return
  accessToken.value = token
  signingIn.value = true
  loginError.value = ''
  try {
    session.value = await request('/session')
    page.value = navigationItems.value[0]?.id || 'experiments'
    enteredToken.value = ''
    if (allowed('experiments')) await loadOverview()
  } catch (cause) {
    accessToken.value = ''
    if (cause.name !== 'AbortError') loginError.value = messageOf(cause)
  } finally {
    signingIn.value = false
  }
}

async function loadAccess() {
  accessLoading.value = true
  try {
    accessEntries.value = await request('/access')
  } catch (cause) {
    if (cause.name !== 'AbortError') error.value = messageOf(cause)
  } finally {
    accessLoading.value = false
  }
}

function issueAccess(payload) {
  return mutateTest(async () => {
    const { token, ...entry } = await request('/access', { method: 'POST', body: payload })
    accessEntries.value = [entry, ...accessEntries.value]
    if (page.value === 'access') issued.value = { ...entry, token }
    statusMessage.value = 'Доступ выдан.'
  })
}

function revokeAccess(id) {
  return mutateTest(async () => {
    const entry = await request(`/access/${id}`, { method: 'DELETE' })
    accessEntries.value = accessEntries.value.map((row) => row.id === id ? entry : row)
    if (issued.value?.id === id) issued.value = null
    statusMessage.value = 'Доступ отозван.'
  })
}

function retryRequest() {
  error.value = ''
  if (selected.value) return loadResults()
  if (page.value === 'access') return loadAccess()
  return loadOverview()
}
</script>

<template>
  <main v-if="!session" class="login-shell">
    <aside class="login-brand-panel">
      <div class="brand login-brand">
        <div class="brand-icon"><FlaskConical :size="26" aria-hidden="true" /></div>
        <div><strong>Эврика</strong></div>
      </div>
      <div class="login-brand-message">
        <h1>Панель<br> команды</h1>
        <p>Заявки клиентов и эксперименты в Telegram.</p>
      </div>
    </aside>
    <div class="login-content">
      <form class="panel login-form" @submit.prevent="signIn">
        <div class="template-icon accent-blue"><KeyRound :size="24" aria-hidden="true" /></div>
        <h2>Вход в панель</h2>
        <p>Введите персональный код доступа.</p>
        <label class="field-label" for="api-token">Код доступа</label>
        <input id="api-token" v-model="enteredToken" type="password" required autofocus autocomplete="off" spellcheck="false">
        <p v-if="loginError" class="inline-error" role="alert">{{ loginError }}</p>
        <button type="submit" class="button button-primary" :disabled="signingIn || !enteredToken.trim()">
          {{ signingIn ? 'Проверяем код…' : 'Войти' }}
        </button>
      </form>
    </div>
  </main>
  <div v-else class="app-shell">
    <aside class="sidebar" aria-label="Основная навигация">
      <button type="button" class="brand" aria-label="Эврика, главная" @click="navigate(navigationItems[0]?.id)">
        <div class="brand-icon"><FlaskConical :size="23" aria-hidden="true" /></div>
        <div><strong>Эврика</strong><small>Рабочее пространство</small></div>
      </button>
      <nav class="side-nav" :class="{ 'wide-nav': navigationItems.length > 4 }">
        <button v-for="item in navigationItems" :key="item.id" class="nav-button" type="button" :aria-label="item.label" :aria-current="page === item.id ? 'page' : undefined" @click="navigate(item.id)">
          <component :is="item.icon" :size="19" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </button>
      </nav>
      <div v-if="activeExperiment" class="sidebar-footer">
        <span class="footer-live" /> <button type="button" @click="openTest(activeExperiment)">{{ activeExperiment.name }}</button>
      </div>
    </aside>

    <main>
      <header class="topbar">
        <nav class="breadcrumbs" aria-label="Расположение">
          <button type="button" @click="navigate(page)">{{ activePage.label }}</button>
          <template v-if="selected">
            <ChevronRight :size="15" aria-hidden="true" />
            <span aria-current="page">{{ selected.name }}</span>
          </template>
        </nav>
        <div class="session-controls">
          <div class="session-name"><strong>{{ session.name }}</strong><small>{{ accessRoles[session.role]?.label }}</small></div>
          <button type="button" class="icon-button bordered" aria-label="Выйти" title="Выйти" @click="signOut()"><LogOut :size="17" aria-hidden="true" /></button>
        </div>
      </header>

      <div class="main-content">
          <div v-if="error" class="banner banner-error" role="alert">
            <CircleAlert :size="18" aria-hidden="true" />
            <span>{{ error }}</span>
            <button type="button" class="small-button" @click="retryRequest">Обновить</button>
            <button type="button" class="icon-button" aria-label="Закрыть сообщение" @click="error = ''"><X :size="17" /></button>
          </div>
          <div v-if="statusMessage" class="banner banner-success" role="status">
            <span>{{ statusMessage }}</span>
            <button type="button" class="icon-button" aria-label="Закрыть сообщение" @click="statusMessage = ''"><X :size="17" /></button>
          </div>

          <template v-if="page === 'experiments' && allowed('experiments') && !selected">
            <header class="page-header">
              <div>
                <h1>Эксперименты</h1>
                <p>Сравнивайте сценарии продаж на группах пользователей Telegram.</p>
              </div>
              <button v-if="isAdmin" type="button" class="button button-primary new-button" :disabled="!metrics.length" @click="newTest()">
                <Plus :size="20" aria-hidden="true" /> Новый эксперимент
              </button>
            </header>

            <section v-if="isAdmin" class="templates-section" aria-labelledby="template-heading">
              <div class="section-header"><h2 id="template-heading">Начните с шаблона</h2></div>
              <div class="templates-grid">
                <button v-for="template in templates" :key="template.id" class="panel template-card" type="button" :disabled="!metrics.length" @click="newTest(template)">
                  <div class="template-icon" :class="'accent-' + template.color"><component :is="template.icon" :size="24" aria-hidden="true" /></div>
                  <span class="template-copy">
                    <strong>{{ template.name }}</strong>
                    <span>{{ template.description }}</span>
                  </span>
                  <Plus class="template-add" :size="20" aria-hidden="true" />
                </button>
              </div>
            </section>

            <section aria-labelledby="experiments-heading">
              <div class="section-header experiments-heading">
                <div class="section-title">
                  <h2 id="experiments-heading">Все эксперименты</h2>
                  <span v-if="experiments.length" class="counter">{{ experiments.length }}</span>
                </div>
              </div>
              <div class="panel table-panel">
                <div v-if="experiments.length" class="table-toolbar">
                  <div class="filters" aria-label="Статус эксперимента">
                    <button v-for="item in filters" :key="item.id" type="button" :aria-pressed="filter === item.id" @click="filter = item.id">{{ item.label }}</button>
                  </div>
                  <label class="search">
                    <Search :size="17" aria-hidden="true" />
                    <input v-model="search" type="search" aria-label="Поиск по названию" placeholder="Поиск">
                  </label>
                </div>
                <div v-if="visibleExperiments.length" class="table-scroll">
                  <table class="experiment-list">
                    <thead><tr><th scope="col">Название</th><th scope="col">Распределение</th><th scope="col">Статус</th><th scope="col">Создан</th></tr></thead>
                    <tbody>
                      <tr v-for="test in visibleExperiments" :key="test.id">
                        <th scope="row"><button class="row-title" type="button" @click="openTest(test)">{{ test.name }}</button></th>
                        <td><span v-for="variant in test.variants" :key="variant.id" class="group-pill" :class="'group-' + variant.id">{{ variant.id.toUpperCase() }} · {{ variant.weight }}%</span></td>
                        <td><span class="status-pill" :class="'status-' + test.status">{{ statusLabels[test.status] }}</span></td>
                        <td class="muted">{{ date(test.created_at) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <div v-else class="empty-state" aria-live="polite">
                  <div class="empty-icon"><FlaskConical :size="26" aria-hidden="true" /></div>
                  <h3>{{ loading ? 'Загружаем эксперименты' : error ? 'Список недоступен' : experiments.length ? 'Ничего не найдено' : 'Пока нет экспериментов' }}</h3>
                  <p v-if="!loading && !error && (experiments.length || isAdmin)">{{ experiments.length ? 'Измените фильтр или поисковый запрос.' : 'Выберите шаблон или настройте свой тест.' }}</p>
                </div>
              </div>
            </section>
          </template>

          <template v-else-if="page === 'experiments' && allowed('experiments') && selected">
            <button class="text-button back-button" type="button" @click="navigate('experiments')"><LayoutGrid :size="17" /> Все эксперименты</button>
            <header class="page-header detail-header">
              <div>
                <div class="detail-title">
                  <h1>{{ selected.name }}</h1>
                  <span class="status-pill" :class="'status-' + selected.status">{{ statusLabels[selected.status] }}</span>
                </div>
                <p v-if="selected.hypothesis">{{ selected.hypothesis }}</p>
              </div>
              <div v-if="isAdmin" class="button-row detail-actions">
                <button v-if="selected.status === 'draft'" type="button" class="button button-outline" :disabled="busy" @click="editTest"><Pencil :size="16" /> Настроить</button>
                <button v-if="selected.status === 'running'" type="button" class="button button-outline" :disabled="busy" @click="setStatus('paused')"><Pause :size="16" /> Пауза</button>
                <button v-if="['running', 'paused'].includes(selected.status)" type="button" class="button button-outline" :disabled="busy || confirming" @click="confirming = true"><Square :size="15" /> Завершить</button>
                <button v-if="['draft', 'paused'].includes(selected.status)" type="button" class="button button-primary" :disabled="busy || confirming" @click="setStatus('running')">
                  <Play :size="16" /> {{ selected.status === 'draft' ? 'Запустить' : 'Продолжить' }}
                </button>
              </div>
            </header>
            <div v-if="isAdmin && confirming" class="banner banner-confirm">
              <span>Завершить набор участников и закрыть эксперимент?</span>
              <button type="button" class="small-button" @click="confirming = false">Отмена</button>
              <button type="button" class="small-button" @click="setStatus('completed')">Завершить</button>
            </div>
            <div class="panel split-panel">
              <div class="section-header"><h2>Группы</h2></div>
              <div class="split-band" aria-hidden="true">
                <div v-for="variant in selected.variants" :key="variant.id" :class="'series-' + variant.id" :style="{ width: variant.weight + '%' }" />
              </div>
              <div class="group-grid">
                <div v-for="variant in selected.variants" :key="variant.id" class="group-description">
                  <span class="group-pill" :class="'group-' + variant.id">{{ variant.id.toUpperCase() }} · {{ variant.weight }}%</span>
                  <div><strong>{{ variant.name }}</strong><p>{{ modeLabels[variant.mode] }} · {{ variant.delay_seconds }} с до обработки</p></div>
                </div>
              </div>
            </div>
            <ExperimentResults
              :experiment="selected"
              :metrics="metrics"
              :results="results"
              :data="dataSource"
              :loading="resultsLoading"
              :busy="busy"
              :read-only="!isAdmin"
              @data="dataSource = $event"
              @refresh="loadResults"
              @simulate="simulate"
              @operator-event="saveOperatorEvent"
            />
          </template>

          <template v-else-if="page === 'metrics' && allowed('metrics')">
            <header class="page-header">
              <div><h1>Метрики</h1><p>Показатели, которые можно добавить в эксперимент.</p></div>
            </header>
            <div class="metric-catalog">
              <article v-for="metric in metrics" :key="metric.id" class="panel metric-card">
                <div class="template-icon" :class="metric.kind === 'rate' ? 'accent-blue' : 'accent-green'">
                  <BarChart3 v-if="metric.kind === 'rate'" :size="23" aria-hidden="true" />
                  <Timer v-else :size="23" aria-hidden="true" />
                </div>
                <h2>{{ metric.label }}</h2>
                <p>{{ metric.description }}</p>
                <span class="status-pill status-draft">{{ metric.kind === 'rate' ? 'Доля участников' : 'Секунды' }}</span>
              </article>
            </div>
          </template>

          <template v-else-if="page === 'telegram' && isAdmin">
            <header class="page-header">
              <div><h1>Telegram</h1><p>Как бот набирает участников и собирает события.</p></div>
            </header>
            <div class="panel connection-panel">
              <div class="section-title">
                <div class="template-icon accent-blue"><MessageCircle :size="23" aria-hidden="true" /></div>
                <div><h2>Участники эксперимента</h2><p>Бот закрепляет подходящий чат за одной группой.</p></div>
              </div>
              <dl class="connection-list">
                <div><dt>Группа ИИ</dt><dd>Бот отвечает после заданной задержки перед обработкой.</dd></div>
                <div><dt>Группа менеджера</dt><dd>Бот направляет уведомление менеджеру. Ответ отправляется вручную из подключённого аккаунта Telegram.</dd></div>
                <div><dt>Подтверждённая продажа</dt><dd>Запишите продажу на вкладке реальных результатов по Telegram ID и номеру заказа.</dd></div>
              </dl>
            </div>
          </template>
          <ApplicationsPanel v-else-if="page === 'applications' && allowed('applications')" :request="request" />
          <DeveloperPanel v-else-if="page === 'developer' && allowed('developer')" :request="request" />
          <AccessPanel
            v-else-if="page === 'access' && isAdmin"
            :entries="accessEntries"
            :issued="issued"
            :busy="busy"
            :loading="accessLoading"
            @issue="issueAccess"
            @revoke="revokeAccess"
            @dismiss="issued = null"
          />
      </div>
    </main>
    <ExperimentForm v-if="isAdmin && form" :initial="form" :metrics="metrics" :error="formError" :busy="busy" @close="form = null" @save="saveTest" />
  </div>
</template>
