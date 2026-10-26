const $ = (id) => document.getElementById(id);

const analyzeBtn = $('analyzeBtn');
const emailText = $('emailText');
const charCount = $('charCount');
const fileInput = $('fileInput');
const dropZone = $('dropZone');
const fileChip = $('fileChip');
const resultEmpty = $('resultEmpty');
const resultContent = $('resultContent');
const suggestedResponse = $('suggestedResponse');
const historyContainer = $('historyContainer');
const clearHistoryBtn = $('clearHistoryBtn');

const HISTORY_KEY = 'emailClassifierHistory';
const HISTORY_LIMIT = 6;
const MAX_FILE_SIZE = 5 * 1024 * 1024;
const ALLOWED_EXTENSIONS = ['txt', 'pdf'];

const EXAMPLES = [
    {
        label: 'Suporte técnico',
        icon: 'fa-screwdriver-wrench',
        text: 'Bom dia,\n\nDesde ontem não consigo acessar o sistema. Ao fazer login aparece a mensagem "erro 500" e a página não carrega. Já tentei limpar o cache e usar outro navegador.\n\nPodem me ajudar com urgência? Tenho relatórios para entregar hoje.\n\nAtenciosamente,\nCarlos',
    },
    {
        label: 'Financeiro',
        icon: 'fa-file-invoice-dollar',
        text: 'Prezados,\n\nA fatura de outubro veio com uma cobrança duplicada referente ao pedido 4521. Solicito a verificação e o estorno do valor cobrado a mais.\n\nObrigada,\nAna Paula',
    },
    {
        label: 'Status de chamado',
        icon: 'fa-list-check',
        text: 'Olá,\n\nGostaria de saber o andamento do chamado 3345, aberto na semana passada. Qual é a previsão para a solução?\n\nAguardo retorno.',
    },
    {
        label: 'Felicitações',
        icon: 'fa-gift',
        text: 'Olá, pessoal!\n\nPassando para desejar um Feliz Natal e um próspero Ano Novo a toda a equipe. Que 2026 seja repleto de conquistas!\n\nAbraços,\nMariana',
    },
    {
        label: 'Agradecimento',
        icon: 'fa-heart',
        text: 'Oi, equipe!\n\nMuito obrigado pelo carinho na minha festa de despedida. Foi um prazer enorme trabalhar com vocês todos esses anos.\n\nUm abraço,\nRoberto',
    },
];

let mode = 'text';
let selectedFile = null;
let currentResult = null;
let history = loadHistory();

/* ---------- Utilidades ---------- */

function showToast(message, type = 'success') {
    const toastEl = $('appToast');
    toastEl.classList.remove('toast-success', 'toast-error');
    toastEl.classList.add(type === 'error' ? 'toast-error' : 'toast-success');
    $('toastBody').textContent = message;
    bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 3500 }).show();
}

function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getExtension(name) {
    return name.includes('.') ? name.split('.').pop().toLowerCase() : '';
}

async function copyText(text) {
    try {
        await navigator.clipboard.writeText(text);
    } catch {
        // navigator.clipboard só existe em HTTPS/localhost; fallback para outros casos
        const helper = document.createElement('textarea');
        helper.value = text;
        helper.style.position = 'fixed';
        helper.style.opacity = '0';
        document.body.appendChild(helper);
        helper.select();
        document.execCommand('copy');
        helper.remove();
    }
}

/* ---------- Tema ---------- */

function applyThemeIcon() {
    const dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
    $('themeToggle').innerHTML = `<i class="fas ${dark ? 'fa-sun' : 'fa-moon'}"></i>`;
}

$('themeToggle').addEventListener('click', () => {
    const next = document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-bs-theme', next);
    try { localStorage.setItem('theme', next); } catch { /* ignorado */ }
    applyThemeIcon();
});

/* ---------- Modo de entrada (texto / arquivo) ---------- */

function setMode(newMode) {
    mode = newMode;
    document.querySelectorAll('.segmented-btn').forEach((btn) => {
        const active = btn.dataset.mode === newMode;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-selected', active);
    });
    $('textPane').classList.toggle('d-none', newMode !== 'text');
    $('filePane').classList.toggle('d-none', newMode !== 'file');
}

document.querySelectorAll('.segmented-btn').forEach((btn) => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode));
});

function updateCharCount() {
    charCount.textContent = `${emailText.value.length} / ${emailText.maxLength}`;
}

emailText.addEventListener('input', updateCharCount);
emailText.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') analyzeEmail();
});

function renderExamples() {
    const container = $('examples');
    EXAMPLES.forEach((example) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'example-chip';
        btn.innerHTML = `<i class="fas ${example.icon} me-1"></i>`;
        btn.append(example.label);
        btn.addEventListener('click', () => {
            setMode('text');
            emailText.value = example.text;
            updateCharCount();
            emailText.focus();
        });
        container.appendChild(btn);
    });
}

/* ---------- Arquivo ---------- */

dropZone.addEventListener('click', () => fileInput.click());
dropZone.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        fileInput.click();
    }
});

['dragenter', 'dragover'].forEach((name) => dropZone.addEventListener(name, (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
}));

['dragleave', 'drop'].forEach((name) => dropZone.addEventListener(name, (e) => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
}));

dropZone.addEventListener('drop', (e) => {
    if (e.dataTransfer.files.length) selectFile(e.dataTransfer.files[0]);
});

fileInput.addEventListener('change', () => {
    if (fileInput.files.length) selectFile(fileInput.files[0]);
});

$('removeFileBtn').addEventListener('click', clearFile);

function selectFile(file) {
    // Valida pela extensão: o MIME type de .txt costuma vir vazio em alguns sistemas
    if (!ALLOWED_EXTENSIONS.includes(getExtension(file.name))) {
        showToast('Formato não suportado. Envie um arquivo .txt ou .pdf.', 'error');
        clearFile();
        return;
    }
    if (file.size > MAX_FILE_SIZE) {
        showToast('Arquivo muito grande. O limite é 5 MB.', 'error');
        clearFile();
        return;
    }

    selectedFile = file;
    $('fileChipName').textContent = file.name;
    $('fileChipSize').textContent = formatBytes(file.size);
    $('fileChipIcon').className = `fas ${getExtension(file.name) === 'pdf' ? 'fa-file-pdf' : 'fa-file-lines'} file-chip-icon`;
    fileChip.classList.remove('d-none');
    dropZone.classList.add('d-none');
}

function clearFile() {
    selectedFile = null;
    fileInput.value = '';
    fileChip.classList.add('d-none');
    dropZone.classList.remove('d-none');
}

/* ---------- Análise ---------- */

function setLoading(loading) {
    analyzeBtn.disabled = loading;
    analyzeBtn.querySelector('.btn-label').classList.toggle('d-none', loading);
    analyzeBtn.querySelector('.btn-loading').classList.toggle('d-none', !loading);
}

async function analyzeEmail() {
    if (analyzeBtn.disabled) return;

    const formData = new FormData();
    if (mode === 'text') {
        const content = emailText.value.trim();
        if (!content) {
            showToast('Digite ou cole o texto do email antes de analisar.', 'error');
            emailText.focus();
            return;
        }
        formData.append('email_text', content);
    } else {
        if (!selectedFile) {
            showToast('Selecione um arquivo .txt ou .pdf para analisar.', 'error');
            return;
        }
        formData.append('email_file', selectedFile);
    }

    setLoading(true);
    try {
        const response = await fetch('/classify', { method: 'POST', body: formData });
        let data;
        try {
            data = await response.json();
        } catch {
            throw new Error(`O servidor respondeu com status ${response.status}.`);
        }

        if (!response.ok) {
            showToast(data.error || 'Não foi possível analisar o email.', 'error');
            return;
        }

        currentResult = { ...data, source: mode === 'file' ? selectedFile.name : null };
        renderResult(currentResult);
        addToHistory(currentResult);
    } catch (error) {
        showToast(`Falha de conexão com o servidor. ${error.message}`, 'error');
    } finally {
        setLoading(false);
    }
}

function renderResult(result) {
    const productive = result.category === 'Produtivo';
    const confidence = Math.round(result.confidence * 100);

    $('categoryCard').classList.toggle('unproductive', !productive);
    $('categoryIcon').innerHTML = `<i class="fas ${productive ? 'fa-briefcase' : 'fa-mug-hot'}"></i>`;
    $('categoryName').textContent = result.category;
    $('categoryHint').textContent = productive
        ? 'Requer uma ação ou resposta específica.'
        : 'Não requer ação imediata.';

    $('confidenceValue').textContent = `${confidence}%`;
    $('confidenceBar').style.width = `${confidence}%`;

    $('methodBadge').innerHTML = result.method === 'ml'
        ? '<i class="fas fa-brain"></i>Modelo de Machine Learning'
        : '<i class="fas fa-key"></i>Heurística de palavras-chave';
    // Emails da caixa de entrada não têm tempo de processamento individual
    const hasTime = typeof result.processing_ms === 'number';
    $('timeBadge').classList.toggle('d-none', !hasTime);
    if (hasTime) $('timeBadge').innerHTML = `<i class="fas fa-bolt"></i>${result.processing_ms} ms`;

    const keywords = $('keywords');
    keywords.replaceChildren(...(result.keywords || []).map((word) => {
        const span = document.createElement('span');
        span.className = 'keyword';
        span.textContent = word;
        return span;
    }));
    $('keywordsBlock').classList.toggle('d-none', !result.keywords || result.keywords.length === 0);

    suggestedResponse.value = result.response;

    resultEmpty.classList.add('d-none');
    resultContent.classList.remove('d-none');
    // Reinicia a animação de entrada
    resultContent.style.animation = 'none';
    void resultContent.offsetWidth;
    resultContent.style.animation = '';

    if (window.innerWidth < 992) {
        $('resultPanel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

$('copyResponseBtn').addEventListener('click', async () => {
    await copyText(suggestedResponse.value);
    showToast('Resposta copiada para a área de transferência.');
});

$('saveResultBtn').addEventListener('click', () => {
    if (!currentResult) return;
    const lines = [
        'RESULTADO DA CLASSIFICAÇÃO DE EMAIL',
        '===================================',
        `Data: ${new Date().toLocaleString('pt-BR')}`,
        currentResult.source ? `Arquivo: ${currentResult.source}` : null,
        `Categoria: ${currentResult.category}`,
        `Confiança: ${Math.round(currentResult.confidence * 100)}%`,
        `Método: ${currentResult.method === 'ml' ? 'Machine Learning (TF-IDF + Regressão Logística)' : 'Palavras-chave'}`,
        currentResult.keywords?.length ? `Termos relevantes: ${currentResult.keywords.join(', ')}` : null,
        '',
        '--- Email analisado ---',
        currentResult.text,
        '',
        '--- Resposta sugerida ---',
        suggestedResponse.value,
    ].filter((line) => line !== null);

    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `classificacao-email-${Date.now()}.txt`;
    link.click();
    URL.revokeObjectURL(link.href);
    showToast('Resultado salvo.');
});

$('newAnalysisBtn').addEventListener('click', () => {
    emailText.value = '';
    updateCharCount();
    clearFile();
    currentResult = null;
    resultContent.classList.add('d-none');
    resultEmpty.classList.remove('d-none');
    setMode('text');
    emailText.focus();
});

analyzeBtn.addEventListener('click', analyzeEmail);

/* ---------- Histórico (salvo no navegador) ---------- */

function loadHistory() {
    try {
        const saved = JSON.parse(localStorage.getItem(HISTORY_KEY));
        return Array.isArray(saved) ? saved : [];
    } catch {
        return [];
    }
}

function saveHistory() {
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(history)); } catch { /* ignorado */ }
}

function addToHistory(result) {
    history.unshift({ ...result, timestamp: new Date().toISOString() });
    history = history.slice(0, HISTORY_LIMIT);
    saveHistory();
    renderHistory();
}

function renderHistory() {
    const productive = history.filter((item) => item.category === 'Produtivo').length;
    $('statTotal').textContent = history.length;
    $('statProductive').textContent = productive;
    $('statUnproductive').textContent = history.length - productive;
    clearHistoryBtn.classList.toggle('d-none', history.length === 0);

    if (history.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'history-empty';
        empty.textContent = 'As análises realizadas aparecerão aqui.';
        historyContainer.replaceChildren(empty);
        return;
    }

    // Construído com textContent (e não innerHTML) para não executar HTML vindo do email
    historyContainer.replaceChildren(...history.map((item) => {
        const card = document.createElement('button');
        card.type = 'button';
        card.className = `history-item${item.category === 'Produtivo' ? '' : ' unproductive'}`;
        card.title = 'Clique para ver este resultado novamente';

        const header = document.createElement('div');
        header.className = 'd-flex justify-content-between align-items-center';
        const category = document.createElement('strong');
        category.className = item.category === 'Produtivo' ? 'text-productive' : 'text-unproductive';
        category.textContent = `${item.category} · ${Math.round(item.confidence * 100)}%`;
        const time = document.createElement('small');
        time.className = 'text-body-secondary';
        time.textContent = new Date(item.timestamp).toLocaleString('pt-BR', {
            day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
        });
        header.append(category, time);

        const snippet = document.createElement('p');
        snippet.className = 'history-snippet';
        snippet.textContent = item.source ? `📎 ${item.source}` : item.text;

        card.append(header, snippet);
        card.addEventListener('click', () => {
            currentResult = item;
            renderResult(item);
            $('analisar').scrollIntoView({ behavior: 'smooth' });
        });
        return card;
    }));
}

clearHistoryBtn.addEventListener('click', () => {
    history = [];
    saveHistory();
    renderHistory();
    showToast('Histórico apagado.');
});

/* ---------- Caixa de entrada (Gmail) ---------- */

const AUTO_REFRESH_MS = 60 * 1000;
const GMAIL_ERRORS = {
    not_configured: 'A integração com o Gmail ainda não foi configurada (falta o credentials.json). Veja docs/GMAIL.md.',
    missing_dependencies: 'Faltam as bibliotecas do Google. Rode "pip install -r requirements.txt" com o venv ativado e reinicie o servidor.',
    invalid_credentials: 'O credentials.json é inválido. Baixe novamente as credenciais do tipo "Aplicativo da Web".',
    denied: 'O acesso ao Gmail não foi autorizado.',
    invalid_state: 'A sessão de login expirou. Tente conectar novamente.',
    auth_failed: 'Não foi possível concluir o login com o Google. Tente novamente.',
};

const inbox = {
    configured: false,
    demo: false,
    messages: [],
    knownIds: new Set(),
    filter: 'all',
    selectedId: null,
    timer: null,
    loading: false,
};

function showInboxPanel(show) {
    $('inboxConnect').classList.toggle('d-none', show);
    $('inboxPanel').classList.toggle('d-none', !show);
    // Filtros do Gmail e atualização automática não se aplicam à demonstração
    $('inboxLiveControls').classList.toggle('d-none', inbox.demo);
}

function setAccountChip(text, icon) {
    const chip = $('inboxAccount');
    chip.classList.toggle('d-none', !text);
    if (!text) return;
    chip.innerHTML = `<i class="${icon}"></i>`;
    chip.append(text);
}

function formatInboxDate(iso) {
    const date = new Date(iso);
    const now = new Date();
    if (date.toDateString() === now.toDateString()) {
        return date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    }
    return date.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' });
}

async function initInbox() {
    try {
        const response = await fetch('/gmail/status');
        const status = await response.json();
        inbox.configured = status.configured;
        if (status.connected) {
            setAccountChip(status.email, 'fab fa-google');
            showInboxPanel(true);
            await loadInbox();
            return;
        }
    } catch {
        // Servidor indisponível: mantém o cartão de conexão
    }
    $('notConfiguredHint').classList.toggle('d-none', inbox.configured);
}

async function loadInbox({ silent = false } = {}) {
    if (inbox.loading) return;
    inbox.loading = true;
    $('refreshInboxBtn').querySelector('i').classList.add('spin');
    if (!silent && inbox.messages.length === 0) {
        renderInboxMessage('<span class="spinner-border spinner-border-sm me-2"></span>Buscando e analisando emails…');
    }

    try {
        const url = inbox.demo
            ? '/gmail/demo'
            : `/gmail/messages?max=${$('inboxMax').value}&filter=${$('inboxSource').value}`;
        const response = await fetch(url);
        const data = await response.json();

        if (response.status === 401) {
            showToast(data.error, 'error');
            disconnectInbox({ remote: false });
            return;
        }
        if (!response.ok) {
            showToast(data.error || 'Não foi possível carregar a caixa de entrada.', 'error');
            return;
        }

        const newIds = data.messages.map((m) => m.id).filter((id) => !inbox.knownIds.has(id));
        if (silent && newIds.length) {
            showToast(`${newIds.length} novo(s) email(s) analisado(s).`);
        }
        const highlight = inbox.knownIds.size > 0 ? new Set(newIds) : new Set();
        newIds.forEach((id) => inbox.knownIds.add(id));
        inbox.messages = data.messages;
        renderInbox(highlight);
        $('inboxFooter').textContent = `Atualizado às ${new Date().toLocaleTimeString('pt-BR')}`
            + (inbox.demo ? ' · Dados fictícios de demonstração' : '');
    } catch (error) {
        if (!silent) showToast(`Falha de conexão com o servidor. ${error.message}`, 'error');
    } finally {
        inbox.loading = false;
        $('refreshInboxBtn').querySelector('i').classList.remove('spin');
        scheduleAutoRefresh();
    }
}

function renderInboxMessage(html) {
    const div = document.createElement('div');
    div.className = 'inbox-empty';
    div.innerHTML = html;
    $('inboxList').replaceChildren(div);
}

function renderInbox(highlight = new Set()) {
    const productive = inbox.messages.filter((m) => m.category === 'Produtivo').length;
    $('countAll').textContent = inbox.messages.length;
    $('countProductive').textContent = productive;
    $('countUnproductive').textContent = inbox.messages.length - productive;

    const visible = inbox.messages.filter((m) => inbox.filter === 'all' || m.category === inbox.filter);
    if (visible.length === 0) {
        renderInboxMessage(inbox.messages.length
            ? 'Nenhum email nesta categoria.'
            : 'Nenhum email encontrado com este filtro.');
        return;
    }

    // Conteúdo dos emails inserido com textContent (vem de terceiros)
    $('inboxList').replaceChildren(...visible.map((message) => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'inbox-item'
            + (message.category === 'Produtivo' ? '' : ' unproductive')
            + (message.id === inbox.selectedId ? ' selected' : '')
            + (highlight.has(message.id) ? ' is-new' : '');

        const dot = document.createElement('span');
        dot.className = 'inbox-dot';

        const main = document.createElement('div');
        main.className = 'inbox-main';
        const line = document.createElement('div');
        line.className = 'inbox-line';
        const from = document.createElement('span');
        from.className = 'inbox-from';
        from.textContent = message.from_name || message.from_email;
        from.title = message.from_email;
        const date = document.createElement('span');
        date.className = 'inbox-date';
        date.textContent = formatInboxDate(message.date);
        line.append(from, date);
        const subject = document.createElement('div');
        subject.className = 'inbox-subject';
        subject.textContent = message.subject;
        const snippet = document.createElement('div');
        snippet.className = 'inbox-snippet';
        snippet.textContent = message.snippet;
        main.append(line, subject, snippet);

        const badge = document.createElement('span');
        badge.className = 'inbox-badge';
        badge.textContent = `${message.category} · ${Math.round(message.confidence * 100)}%`;

        item.append(dot, main, badge);
        item.addEventListener('click', () => openInboxMessage(message));
        return item;
    }));
}

function openInboxMessage(message) {
    inbox.selectedId = message.id;
    renderInbox();
    setMode('text');
    emailText.value = message.text;
    updateCharCount();
    currentResult = { ...message, source: `${message.subject} (de ${message.from_email})` };
    renderResult(currentResult);
    $('analisar').scrollIntoView({ behavior: 'smooth' });
}

function scheduleAutoRefresh() {
    clearTimeout(inbox.timer);
    const active = !$('inboxPanel').classList.contains('d-none');
    if (active && !inbox.demo && $('autoRefresh').checked) {
        inbox.timer = setTimeout(() => loadInbox({ silent: true }), AUTO_REFRESH_MS);
    }
}

async function disconnectInbox({ remote = true } = {}) {
    clearTimeout(inbox.timer);
    if (remote && !inbox.demo) {
        try { await fetch('/gmail/logout', { method: 'POST' }); } catch { /* ignorado */ }
        showToast('Conta desconectada.');
    }
    Object.assign(inbox, { demo: false, messages: [], knownIds: new Set(), selectedId: null });
    setAccountChip(null);
    showInboxPanel(false);
}

$('demoInboxBtn').addEventListener('click', () => {
    inbox.demo = true;
    setAccountChip('Modo demonstração', 'fas fa-flask');
    showInboxPanel(true);
    loadInbox();
});

$('connectGmailBtn').addEventListener('click', (e) => {
    if (!inbox.configured) {
        e.preventDefault();
        showToast(GMAIL_ERRORS.not_configured, 'error');
    }
});

document.querySelectorAll('#inboxFilter .segmented-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
        inbox.filter = btn.dataset.filter;
        document.querySelectorAll('#inboxFilter .segmented-btn').forEach((b) => {
            b.classList.toggle('active', b === btn);
        });
        renderInbox();
    });
});

['inboxSource', 'inboxMax'].forEach((id) => $(id).addEventListener('change', () => {
    inbox.messages = [];
    loadInbox();
}));
$('refreshInboxBtn').addEventListener('click', () => loadInbox());
$('autoRefresh').addEventListener('change', scheduleAutoRefresh);
$('disconnectBtn').addEventListener('click', () => disconnectInbox());

/* ---------- Inicialização ---------- */

$('year').textContent = new Date().getFullYear();
applyThemeIcon();
renderExamples();
renderHistory();
updateCharCount();

initInbox();

const params = new URLSearchParams(window.location.search);

// Erro devolvido pelo login com o Google (/?gmail_error=...)
if (params.has('gmail_error')) {
    showToast(GMAIL_ERRORS[params.get('gmail_error')] || 'Erro na conexão com o Gmail.', 'error');
    params.delete('gmail_error');
    const query = params.toString();
    // window.history: "history" neste arquivo é o histórico de análises
    window.history.replaceState(null, '', window.location.pathname + (query ? `?${query}` : '') + window.location.hash);
}

// Permite abrir a página já com um texto: /?text=...
// (URLSearchParams já decodifica o valor; decodificar de novo quebrava com "%")
const prefillText = params.get('text');
if (prefillText) {
    emailText.value = prefillText.slice(0, emailText.maxLength);
    updateCharCount();
}
