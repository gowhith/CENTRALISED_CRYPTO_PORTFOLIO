// Centralised Crypto AI Chatbot Widget
// Included on every page - conversation persists across pages per logged-in user

const CHATBOT_SERVICE_URL = 'http://localhost:8007';

let chatSessionId = null;
let chatOpen = false;
let chatSending = false;
let chatHistoryLoaded = false;

// Inject chat widget HTML into the page
function initChatWidget() {
    if (document.getElementById('chat-widget')) {
        return;
    }

    const widget = document.createElement('div');
    widget.id = 'chat-widget';
    widget.innerHTML = `
        <!-- Floating toggle button -->
        <button id="chat-toggle" onclick="toggleChat()" title="Centralised Crypto AI Assistant">
            <svg id="chat-icon-open" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
            </svg>
            <svg id="chat-icon-close" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="display:none">
                <line x1="18" y1="6" x2="6" y2="18"/>
                <line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
            <span class="chat-toggle-text">Ask CC AI</span>
        </button>

        <!-- Chat panel -->
        <div id="chat-panel">
            <div id="chat-header">
                <div class="chat-header-info">
                    <div class="chat-avatar">AI</div>
                    <div>
                        <div class="chat-title">CC AI</div>
                        <div class="chat-subtitle">Finance Assistant</div>
                    </div>
                </div>
                <div class="chat-header-actions">
                    <button class="chat-clear-btn" onclick="clearChatSession()" title="New conversation">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="1 4 1 10 7 10"/>
                            <path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>
                        </svg>
                    </button>
                    <button class="chat-close-btn" onclick="toggleChat()">
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <line x1="18" y1="6" x2="6" y2="18"/>
                            <line x1="6" y1="6" x2="18" y2="18"/>
                        </svg>
                    </button>
                </div>
            </div>

            <div id="chat-messages">
                <div class="chat-msg bot">
                    <div class="chat-msg-content">
                        <p>Hi! I'm CC AI, your crypto finance assistant. I can help with:</p>
                        <ul>
                            <li>Live crypto prices</li>
                            <li>Portfolio analysis & risk</li>
                            <li>Market trends & top movers</li>
                            <li>Rebalancing suggestions</li>
                        </ul>
                        <p>Try asking something!</p>
                    </div>
                </div>
            </div>

            <div id="chat-suggestions">
                <button class="chat-suggestion" onclick="sendSuggestion('BTC price')">BTC Price</button>
                <button class="chat-suggestion" onclick="sendSuggestion('Top movers today')">Top Movers</button>
                <button class="chat-suggestion" onclick="sendSuggestion('Show my portfolio')">My Portfolio</button>
            </div>

            <form id="chat-input-form" onsubmit="handleChatSubmit(event)">
                <input
                    type="text"
                    id="chat-input"
                    placeholder="Ask about crypto, portfolio..."
                    autocomplete="off"
                    maxlength="2000"
                />
                <button type="submit" id="chat-send-btn" title="Send">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <line x1="22" y1="2" x2="11" y2="13"/>
                        <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                    </svg>
                </button>
            </form>
        </div>
    `;
    document.body.appendChild(widget);

    // Load conversation history if user is logged in
    loadChatHistory();

    updateChatWidgetMode();
    maybeOpenChatAfterAuth();
}

// Load existing conversation from backend (persists across page navigations)
async function loadChatHistory() {
    if (chatHistoryLoaded) return;

    const token = localStorage.getItem('accessToken');
    if (!token) return;

    try {
        const response = await fetch(`${CHATBOT_SERVICE_URL}/v1/chatbot/history`, {
            headers: { 'Authorization': `Bearer ${token}` },
        });

        if (!response.ok) return;

        const data = await response.json();
        chatHistoryLoaded = true;

        if (data.session_id) {
            chatSessionId = data.session_id;
        }

        if (data.messages && data.messages.length > 0) {
            const container = document.getElementById('chat-messages');
            // Clear the default welcome message
            container.innerHTML = '';

            // Render all previous messages
            for (const msg of data.messages) {
                appendMessage(msg.role === 'user' ? 'user' : 'bot', msg.content);
            }

            // Hide suggestions since conversation is already active
            const suggestions = document.getElementById('chat-suggestions');
            if (suggestions) suggestions.style.display = 'none';
        }
    } catch (error) {
        // Silently fail - chat will just start fresh
        console.log('Chat history not available:', error.message);
    }
}

function toggleChat() {
    chatOpen = !chatOpen;
    const panel = document.getElementById('chat-panel');
    const iconOpen = document.getElementById('chat-icon-open');
    const iconClose = document.getElementById('chat-icon-close');
    const toggle = document.getElementById('chat-toggle');

    if (chatOpen) {
        panel.classList.add('open');
        toggle.classList.add('active');
        iconOpen.style.display = 'none';
        iconClose.style.display = 'block';
        document.getElementById('chat-input').focus();
    } else {
        panel.classList.remove('open');
        toggle.classList.remove('active');
        iconOpen.style.display = 'block';
        iconClose.style.display = 'none';
    }
}

function updateChatWidgetMode() {
    const widget = document.getElementById('chat-widget');
    if (!widget || !document.body) return;

    const token = localStorage.getItem('accessToken');
    const isDashboardPage = document.body.classList.contains('theme-dashboard');
    widget.classList.toggle('chat-logged-in', Boolean(token && isDashboardPage));
}

function maybeOpenChatAfterAuth() {
    const token = localStorage.getItem('accessToken');
    const shouldOpen = sessionStorage.getItem('ccOpenChatAfterAuth') === '1';
    const isDashboardPage = document.body && document.body.classList.contains('theme-dashboard');

    if (!token || !shouldOpen || !isDashboardPage) {
        return;
    }

    sessionStorage.removeItem('ccOpenChatAfterAuth');

    window.setTimeout(() => {
        if (!chatOpen) {
            toggleChat();
        }
    }, 320);
}

function sendSuggestion(text) {
    document.getElementById('chat-input').value = text;
    handleChatSubmit(new Event('submit'));
}

async function handleChatSubmit(event) {
    event.preventDefault();
    const input = document.getElementById('chat-input');
    const message = input.value.trim();
    if (!message || chatSending) return;

    // Check auth - use accessToken from global scope or localStorage
    const token = (typeof accessToken !== 'undefined' && accessToken) || localStorage.getItem('accessToken');
    if (!token) {
        appendMessage('bot', 'Please log in first to use the chatbot.');
        return;
    }

    // Add user message to UI
    appendMessage('user', message);
    input.value = '';
    chatSending = true;

    // Hide suggestions after first message
    const suggestions = document.getElementById('chat-suggestions');
    if (suggestions) suggestions.style.display = 'none';

    // Show typing indicator
    const typingId = showTyping();

    try {
        const response = await fetch(`${CHATBOT_SERVICE_URL}/v1/chatbot/chat`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`,
            },
            body: JSON.stringify({
                message: message,
                session_id: chatSessionId,
            }),
        });

        removeTyping(typingId);

        if (response.ok) {
            const data = await response.json();
            chatSessionId = data.session_id;

            // Render bot response
            appendBotResponse(data);
        } else if (response.status === 401) {
            // Token expired - try refresh if authFetch is available
            if (typeof authFetch === 'function') {
                const retryResponse = await authFetch(`${CHATBOT_SERVICE_URL}/v1/chatbot/chat`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        message: message,
                        session_id: chatSessionId,
                    }),
                });
                if (retryResponse.ok) {
                    const data = await retryResponse.json();
                    chatSessionId = data.session_id;
                    appendBotResponse(data);
                } else {
                    appendMessage('bot', 'Session expired. Please log in again.');
                }
            } else {
                appendMessage('bot', 'Session expired. Please log in again.');
            }
        } else {
            const err = await response.json().catch(() => ({}));
            appendMessage('bot', `Error: ${err.detail || 'Failed to get response. Please try again.'}`);
        }
    } catch (error) {
        removeTyping(typingId);
        appendMessage('bot', 'Connection error. Make sure the chatbot service is running.');
    } finally {
        chatSending = false;
    }
}

// Clear current session and start fresh
async function clearChatSession() {
    const token = (typeof accessToken !== 'undefined' && accessToken) || localStorage.getItem('accessToken');
    if (token) {
        try {
            await fetch(`${CHATBOT_SERVICE_URL}/v1/chatbot/session/end`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
            });
        } catch (e) { /* ignore */ }
    }

    chatSessionId = null;
    chatHistoryLoaded = false;

    // Reset chat UI
    const container = document.getElementById('chat-messages');
    container.innerHTML = `
        <div class="chat-msg bot">
            <div class="chat-msg-content">
                <p>Hi! I'm CC AI, your crypto finance assistant. I can help with:</p>
                <ul>
                    <li>Live crypto prices</li>
                    <li>Portfolio analysis & risk</li>
                    <li>Market trends & top movers</li>
                    <li>Rebalancing suggestions</li>
                </ul>
                <p>Try asking something!</p>
            </div>
        </div>
    `;

    // Show suggestions again
    const suggestions = document.getElementById('chat-suggestions');
    if (suggestions) suggestions.style.display = 'flex';
}

// Called on logout - clears chat session on the backend
async function endChatSession() {
    const token = (typeof accessToken !== 'undefined' && accessToken) || localStorage.getItem('accessToken');
    if (token) {
        try {
            await fetch(`${CHATBOT_SERVICE_URL}/v1/chatbot/session/end`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
            });
        } catch (e) { /* ignore */ }
    }
    chatSessionId = null;
    chatHistoryLoaded = false;
}

function appendMessage(role, text) {
    const container = document.getElementById('chat-messages');
    const msg = document.createElement('div');
    msg.className = `chat-msg ${role === 'user' ? 'user' : 'bot'}`;

    const content = document.createElement('div');
    content.className = 'chat-msg-content';
    content.innerHTML = renderMarkdown(text);

    msg.appendChild(content);
    container.appendChild(msg);
    container.scrollTop = container.scrollHeight;
}

function appendBotResponse(data) {
    const container = document.getElementById('chat-messages');
    const msg = document.createElement('div');
    msg.className = 'chat-msg bot';

    let html = `<div class="chat-msg-content">${renderMarkdown(data.message)}</div>`;

    // Portfolio holdings table
    if (data.portfolio && data.portfolio.top_holdings && data.portfolio.top_holdings.length > 0) {
        const p = data.portfolio;
        html += '<div class="chat-portfolio-card">';
        html += `<div class="chat-portfolio-header">
            <span class="chat-portfolio-label">Portfolio Value</span>
            <span class="chat-portfolio-total">$${formatNum(p.total_value_usd)}</span>
        </div>`;
        html += `<div class="chat-portfolio-meta">${p.holdings_count} assets across ${(p.providers || []).join(', ') || 'connected wallets'}</div>`;
        html += '<div class="chat-holdings-list">';
        for (const h of p.top_holdings) {
            const pct = h.percentage || 0;
            html += `
                <div class="chat-holding-row">
                    <div class="chat-holding-info">
                        <span class="chat-holding-symbol">${h.symbol || '?'}</span>
                        <span class="chat-holding-qty">${h.quantity || '0'} units</span>
                    </div>
                    <div class="chat-holding-values">
                        <span class="chat-holding-usd">$${formatNum(h.usd_value)}</span>
                        <span class="chat-holding-pct">${pct.toFixed(1)}%</span>
                    </div>
                    <div class="chat-holding-bar-wrap">
                        <div class="chat-holding-bar" style="width: ${Math.min(pct, 100)}%"></div>
                    </div>
                </div>
            `;
        }
        html += '</div></div>';
    }

    // Market data cards
    if (data.market_data && data.market_data.length > 0) {
        html += '<div class="chat-market-cards">';
        for (const md of data.market_data) {
            const change24h = md.price_change_24h_pct;
            const changeClass = change24h >= 0 ? 'positive' : 'negative';
            const changeSign = change24h >= 0 ? '+' : '';
            html += `
                <div class="chat-market-card">
                    <div class="chat-market-symbol">${md.asset}</div>
                    <div class="chat-market-price">$${formatNum(md.current_price)}</div>
                    ${change24h != null ? `<div class="chat-market-change ${changeClass}">${changeSign}${change24h.toFixed(1)}%</div>` : ''}
                    ${md.high_7d ? `<div class="chat-market-range">7D: $${formatNum(md.low_7d)} - $${formatNum(md.high_7d)}</div>` : ''}
                </div>
            `;
        }
        html += '</div>';
    }

    // Action buttons
    if (data.actions && data.actions.length > 0) {
        html += '<div class="chat-actions">';
        for (const action of data.actions) {
            const label = formatActionLabel(action);
            if (label) {
                html += `<button class="chat-action-btn" onclick="handleChatAction('${action.type}', '${action.asset || ''}', '${action.window || ''}')">${label}</button>`;
            }
        }
        html += '</div>';
    }

    msg.innerHTML = html;
    container.appendChild(msg);
    container.scrollTop = container.scrollHeight;
}

function showTyping() {
    const container = document.getElementById('chat-messages');
    const typing = document.createElement('div');
    const id = 'typing-' + Date.now();
    typing.id = id;
    typing.className = 'chat-msg bot';
    typing.innerHTML = `
        <div class="chat-msg-content chat-typing">
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
            <span class="typing-dot"></span>
        </div>
    `;
    container.appendChild(typing);
    container.scrollTop = container.scrollHeight;
    return id;
}

function removeTyping(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
}

function renderMarkdown(text) {
    if (!text) return '';
    return text
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        // Bold
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        // Italic
        .replace(/\*(.+?)\*/g, '<em>$1</em>')
        // Bullet points
        .replace(/^[\s]*[-*]\s+(.+)$/gm, '<li>$1</li>')
        // Wrap consecutive <li> in <ul>
        .replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>')
        // Line breaks
        .replace(/\n/g, '<br>');
}

function formatNum(val) {
    if (val == null) return '—';
    const num = parseFloat(val);
    if (num >= 1000) return num.toLocaleString('en-US', { maximumFractionDigits: 0 });
    if (num >= 1) return num.toLocaleString('en-US', { maximumFractionDigits: 2 });
    return num.toLocaleString('en-US', { maximumFractionDigits: 6 });
}

function formatActionLabel(action) {
    switch (action.type) {
        case 'VIEW_CHART':
            return `View ${action.asset || ''} ${action.window || '7D'} Chart`;
        case 'SET_ALERT':
            return `Set ${action.asset || ''} Alert`;
        case 'REBALANCE':
            return `Rebalance ${action.asset || 'Portfolio'}`;
        case 'DIVERSIFY':
            return 'Diversification Tips';
        case 'RISK_WARNING':
            return 'Review Risk';
        default:
            return null;
    }
}

function handleChatAction(type, asset, window) {
    switch (type) {
        case 'VIEW_CHART':
            sendSuggestion(`Show me ${asset} ${window || '7D'} high and low`);
            break;
        case 'SET_ALERT':
            sendSuggestion(`Should I set an alert for ${asset}?`);
            break;
        case 'REBALANCE':
            sendSuggestion(`How should I rebalance ${asset} in my portfolio?`);
            break;
        case 'DIVERSIFY':
            sendSuggestion('What assets should I diversify into?');
            break;
        case 'RISK_WARNING':
            sendSuggestion('Give me a detailed risk assessment of my portfolio');
            break;
    }
}

function mountChatWidget() {
    if (!document.body) {
        window.requestAnimationFrame(mountChatWidget);
        return;
    }

    initChatWidget();
    updateChatWidgetMode();
    maybeOpenChatAfterAuth();
}

// Initialize reliably on fresh loads and restored pages
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mountChatWidget, { once: true });
} else {
    mountChatWidget();
}

window.addEventListener('pageshow', mountChatWidget);
