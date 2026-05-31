// Centralised Crypto Portfolio Tracker - Frontend Application

// Configuration
const API_BASE_URL = 'http://localhost:8000'; // API Gateway
const AUTH_SERVICE_URL = 'http://localhost:8001';
const INTEGRATION_SERVICE_URL = 'http://localhost:8002';
const PORTFOLIO_SERVICE_URL = 'http://localhost:8003';
const GEMINI_API_SERVICE_URL = 'http://localhost:8004'; // Gemini API Service

// State
let accessToken = localStorage.getItem('accessToken');
let refreshToken = localStorage.getItem('refreshToken');
let currentUser = null;
let isRefreshing = false;

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    checkAuth();
    checkOAuthCallback();
});

// Authenticated fetch wrapper with automatic token refresh
async function authFetch(url, options = {}) {
    // Add authorization header
    options.headers = {
        ...options.headers,
        'Authorization': `Bearer ${accessToken}`,
    };

    let response = await fetch(url, options);

    // If 401, try to refresh token
    if (response.status === 401 && refreshToken && !isRefreshing) {
        isRefreshing = true;
        const refreshed = await refreshAccessToken();
        isRefreshing = false;

        if (refreshed) {
            // Retry the original request with new token
            options.headers['Authorization'] = `Bearer ${accessToken}`;
            response = await fetch(url, options);
        } else {
            // Refresh failed, logout
            handleLogout();
            throw new Error('Session expired. Please login again.');
        }
    }

    return response;
}

// Refresh access token
async function refreshAccessToken() {
    try {
        const response = await fetch(`${AUTH_SERVICE_URL}/v1/auth/refresh`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ refresh_token: refreshToken }),
        });

        if (response.ok) {
            const data = await response.json();
            accessToken = data.access_token;
            if (data.refresh_token) {
                refreshToken = data.refresh_token;
                localStorage.setItem('refreshToken', refreshToken);
            }
            localStorage.setItem('accessToken', accessToken);
            return true;
        }
    } catch (error) {
        console.error('Failed to refresh token:', error);
    }
    return false;
}

// Check for OAuth callback parameters
function checkOAuthCallback() {
    const urlParams = new URLSearchParams(window.location.search);
    const provider = urlParams.get('provider');
    const accountId = urlParams.get('account_id');
    const error = urlParams.get('error');

    if (provider === 'gemini') {
        if (accountId) {
            showToast('Gemini account connected successfully!', 'success');
            // Clear URL params
            window.history.replaceState({}, document.title, window.location.pathname);
            // Refresh data
            setTimeout(() => {
                loadDashboardData();
            }, 1000);
        } else if (error) {
            showToast(`Connection failed: ${error}`, 'error');
            window.history.replaceState({}, document.title, window.location.pathname);
        }
    }
}

// Authentication
function checkAuth() {
    if (accessToken) {
        showDashboard();
        loadDashboardData();
    } else {
        showAuth();
    }
}

function showAuth() {
    document.getElementById('auth-section').style.display = 'block';
    document.getElementById('dashboard-section').style.display = 'none';
}

function showDashboard() {
    document.getElementById('auth-section').style.display = 'none';
    document.getElementById('dashboard-section').style.display = 'block';
}

function showLogin() {
    document.getElementById('login-form').style.display = 'block';
    document.getElementById('register-form').style.display = 'none';
    hideError();
}

function showRegister() {
    document.getElementById('login-form').style.display = 'none';
    document.getElementById('register-form').style.display = 'block';
    hideError();
}

function showError(message) {
    const errorEl = document.getElementById('auth-error');
    errorEl.textContent = message;
    errorEl.style.display = 'block';
}

function hideError() {
    document.getElementById('auth-error').style.display = 'none';
}

async function handleLogin(event) {
    event.preventDefault();
    hideError();

    const email = document.getElementById('login-email').value;
    const password = document.getElementById('login-password').value;

    try {
        const response = await fetch(`${AUTH_SERVICE_URL}/v1/auth/login`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ email, password }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Login failed');
        }

        // Store tokens
        accessToken = data.access_token;
        refreshToken = data.refresh_token;
        localStorage.setItem('accessToken', accessToken);
        localStorage.setItem('refreshToken', refreshToken);

        showToast('Login successful!', 'success');
        showDashboard();
        loadDashboardData();

    } catch (error) {
        showError(error.message);
    }
}

async function handleRegister(event) {
    event.preventDefault();
    hideError();

    const email = document.getElementById('register-email').value;
    const password = document.getElementById('register-password').value;

    try {
        const response = await fetch(`${AUTH_SERVICE_URL}/v1/auth/register`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ email, password }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Registration failed');
        }

        // Store tokens
        accessToken = data.access_token;
        refreshToken = data.refresh_token;
        localStorage.setItem('accessToken', accessToken);
        localStorage.setItem('refreshToken', refreshToken);

        showToast('Account created successfully!', 'success');
        showDashboard();
        loadDashboardData();

    } catch (error) {
        showError(error.message);
    }
}

function handleLogout() {
    // Revoke refresh token
    if (refreshToken) {
        fetch(`${AUTH_SERVICE_URL}/v1/auth/logout`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ refresh_token: refreshToken }),
        }).catch(() => {});
    }

    // Clear state
    accessToken = null;
    refreshToken = null;
    currentUser = null;
    localStorage.removeItem('accessToken');
    localStorage.removeItem('refreshToken');

    showToast('Logged out successfully', 'success');
    showAuth();
}

// Dashboard Data
async function loadDashboardData() {
    await Promise.all([
        loadUserProfile(),
        loadConnectedAccounts(),
        loadHoldings(),
        loadTransactions(),
        loadPortfolioSummary(),
    ]);
}

async function loadUserProfile() {
    try {
        const response = await authFetch(`${AUTH_SERVICE_URL}/v1/auth/me`);

        if (response.ok) {
            currentUser = await response.json();
            document.getElementById('user-email').textContent = currentUser.email;
        }
    } catch (error) {
        console.error('Failed to load user profile:', error);
    }
}

async function loadConnectedAccounts() {
    try {
        // Load OAuth connected accounts
        const oauthResponse = await authFetch(`${INTEGRATION_SERVICE_URL}/v1/integrations/accounts`);

        // Load API key connected accounts
        const apiKeyResponse = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/api-key`);

        let oauthAccounts = [];
        let apiKeyAccounts = [];

        if (oauthResponse.ok) {
            const data = await oauthResponse.json();
            oauthAccounts = data.accounts || [];
        }

        if (apiKeyResponse.ok) {
            const data = await apiKeyResponse.json();
            apiKeyAccounts = (data.api_keys || []).map(key => ({
                id: key.id,
                provider: key.provider,
                label: key.label,
                status: key.status,
                last_synced_at: key.last_synced_at,
                connection_type: 'api_key',
                permissions: key.permissions,
            }));
        }

        // Add default Gemini account (using backend default credentials) if no custom key exists
        const hasGeminiKey = apiKeyAccounts.some(a => a.provider === 'gemini');
        if (!hasGeminiKey) {
            apiKeyAccounts.push({
                id: 'default',
                provider: 'gemini',
                label: 'Gemini (Default - Testing)',
                status: 'active',
                last_synced_at: null,
                connection_type: 'default',
                permissions: 'read-only',
            });
        }

        const allAccounts = [...oauthAccounts, ...apiKeyAccounts];
        renderConnectedAccounts(allAccounts);
        document.getElementById('connected-count').textContent = allAccounts.length;

    } catch (error) {
        console.error('Failed to load connected accounts:', error);
    }
}

async function loadHoldings() {
    try {
        const response = await authFetch(`${PORTFOLIO_SERVICE_URL}/v1/portfolio/holdings`);

        if (response.ok) {
            const data = await response.json();
            console.log('Holdings loaded:', data);
            renderHoldings(data.holdings);
            document.getElementById('assets-count').textContent = data.total || data.holdings?.length || 0;
        } else {
            console.error('Holdings response not ok:', response.status);
        }
    } catch (error) {
        console.error('Failed to load holdings:', error);
    }
}

async function loadTransactions() {
    try {
        const response = await authFetch(`${PORTFOLIO_SERVICE_URL}/v1/portfolio/transactions?limit=10`);

        if (response.ok) {
            const data = await response.json();
            renderTransactions(data.transactions);
        }
    } catch (error) {
        console.error('Failed to load transactions:', error);
    }
}

async function loadPortfolioSummary() {
    try {
        const response = await authFetch(`${PORTFOLIO_SERVICE_URL}/v1/portfolio/summary`);

        if (response.ok) {
            const data = await response.json();
            console.log('Portfolio summary loaded:', data);
            const value = parseFloat(data.total_value_usd) || 0;
            document.getElementById('total-value').textContent = formatCurrency(value);
        } else {
            console.error('Summary response not ok:', response.status);
        }
    } catch (error) {
        console.error('Failed to load portfolio summary:', error);
    }
}

// Render Functions
function renderConnectedAccounts(accounts) {
    const container = document.getElementById('connected-accounts');

    if (!accounts || accounts.length === 0) {
        container.innerHTML = '<p class="empty-state">No accounts connected yet. Click "Add Account" to get started.</p>';
        return;
    }

    container.innerHTML = accounts.map(account => {
        const isApiKey = account.connection_type === 'api_key';
        const isDefault = account.connection_type === 'default';
        const displayName = account.label || capitalizeFirst(account.provider);

        let connectionBadge;
        if (isDefault) {
            connectionBadge = '<span class="badge badge-default">Default</span>';
        } else if (isApiKey) {
            connectionBadge = '<span class="badge badge-api">API Key</span>';
        } else {
            connectionBadge = '<span class="badge badge-oauth">OAuth</span>';
        }

        return `
            <div class="account-item">
                <div class="account-info">
                    <div class="account-logo gemini-bg">
                        <svg width="24" height="24" viewBox="0 0 48 48" fill="none">
                            <path d="M24 8L16 16H32L24 8Z" fill="white"/>
                            <path d="M24 40L32 32H16L24 40Z" fill="white"/>
                            <rect x="20" y="16" width="8" height="16" fill="white"/>
                        </svg>
                    </div>
                    <div class="account-details">
                        <h4>${displayName} ${connectionBadge}</h4>
                        <p>Last synced: ${account.last_synced_at ? formatDate(account.last_synced_at) : 'Never'}</p>
                        ${account.status ? `<p class="status ${account.status === 'active' ? 'status-active' : 'status-inactive'}">Status: ${capitalizeFirst(account.status)}</p>` : ''}
                    </div>
                </div>
                <div class="account-actions">
                    ${isDefault ? `
                        <button onclick="viewGeminiAccount()" class="btn btn-outline btn-sm">View Details</button>
                        <button onclick="syncGeminiToPortfolio()" class="btn btn-outline btn-sm">Sync to Portfolio</button>
                    ` : isApiKey ? `
                        <button onclick="showGeminiDetailsModal('${account.id}')" class="btn btn-outline btn-sm">Details</button>
                        <button onclick="syncGeminiToPortfolio()" class="btn btn-outline btn-sm">Sync</button>
                        <button onclick="deleteGeminiApiKey('${account.id}')" class="btn btn-outline btn-sm btn-danger">Disconnect</button>
                    ` : `
                        <button onclick="syncAccount('${account.id}')" class="btn btn-outline btn-sm">Sync</button>
                        <button onclick="disconnectAccount('${account.id}')" class="btn btn-outline btn-sm btn-danger">Disconnect</button>
                    `}
                </div>
            </div>
        `;
    }).join('');
}

function renderHoldings(holdings) {
    const container = document.getElementById('holdings-list');

    if (!holdings || holdings.length === 0) {
        container.innerHTML = '<p class="empty-state">Connect an exchange account to see your holdings.</p>';
        return;
    }

    container.innerHTML = holdings.map(holding => `
        <div class="holding-card">
            <div class="holding-header">
                <div class="holding-symbol">${holding.symbol.substring(0, 3)}</div>
                <div>
                    <div class="holding-name">${holding.name || holding.symbol}</div>
                    <div class="holding-quantity">${formatNumber(holding.quantity)} ${holding.symbol}</div>
                </div>
            </div>
            <div class="holding-value">${holding.usd_value ? formatCurrency(parseFloat(holding.usd_value)) : '-'}</div>
        </div>
    `).join('');
}

function renderTransactions(transactions) {
    const container = document.getElementById('transactions-list');

    if (!transactions || transactions.length === 0) {
        container.innerHTML = '<p class="empty-state">No transactions to display.</p>';
        return;
    }

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Symbol</th>
                    <th>Quantity</th>
                    <th>Price</th>
                </tr>
            </thead>
            <tbody>
                ${transactions.map(tx => `
                    <tr>
                        <td>${formatDate(tx.tx_time)}</td>
                        <td class="${tx.side === 'buy' ? 'tx-buy' : 'tx-sell'}">${capitalizeFirst(tx.side || '-')}</td>
                        <td>${tx.symbol}</td>
                        <td>${tx.quantity ? formatNumber(tx.quantity) : '-'}</td>
                        <td>${tx.price ? formatCurrency(parseFloat(tx.price)) : '-'}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

// Connect Account Modal
function showConnectModal() {
    document.getElementById('connect-modal').style.display = 'flex';
}

function hideConnectModal() {
    document.getElementById('connect-modal').style.display = 'none';
}

// View Gemini Account (using default credentials from backend)
function viewGeminiAccount() {
    hideConnectModal();
    document.getElementById('gemini-details-modal').style.display = 'flex';
    showTab('balances');
    loadGeminiBalances();
}

// Gemini API Key Connection (for custom keys)
function showGeminiApiKeyForm() {
    hideConnectModal();
    document.getElementById('gemini-api-modal').style.display = 'flex';
    document.getElementById('api-key-error').style.display = 'none';
    // Clear form
    document.getElementById('gemini-api-key').value = '';
    document.getElementById('gemini-api-secret').value = '';
    document.getElementById('gemini-key-label').value = '';
}

function hideGeminiApiKeyForm() {
    document.getElementById('gemini-api-modal').style.display = 'none';
}

async function handleGeminiApiKeyConnect(event) {
    event.preventDefault();

    const apiKey = document.getElementById('gemini-api-key').value.trim();
    const apiSecret = document.getElementById('gemini-api-secret').value.trim();
    const label = document.getElementById('gemini-key-label').value.trim();
    const errorEl = document.getElementById('api-key-error');
    const connectBtn = document.getElementById('connect-api-btn');

    errorEl.style.display = 'none';
    connectBtn.disabled = true;
    connectBtn.textContent = 'Connecting...';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/api-key/connect`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                api_key: apiKey,
                api_secret: apiSecret,
                label: label || undefined,
            }),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Failed to connect API key');
        }

        hideGeminiApiKeyForm();
        showToast('Gemini account connected successfully!', 'success');
        loadDashboardData();
        loadGeminiApiKeys();

    } catch (error) {
        errorEl.textContent = error.message;
        errorEl.style.display = 'block';
    } finally {
        connectBtn.disabled = false;
        connectBtn.textContent = 'Connect';
    }
}

// Load Gemini API Keys
async function loadGeminiApiKeys() {
    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/api-key`);

        if (response.ok) {
            const data = await response.json();
            return data.api_keys || [];
        }
    } catch (error) {
        console.error('Failed to load Gemini API keys:', error);
    }
    return [];
}

// Gemini Details Modal
function showGeminiDetailsModal(keyId) {
    document.getElementById('gemini-details-modal').style.display = 'flex';
    document.getElementById('gemini-details-modal').dataset.keyId = keyId;
    showTab('balances');
    loadGeminiBalances();
}

function hideGeminiDetailsModal() {
    document.getElementById('gemini-details-modal').style.display = 'none';
}

function showTab(tabName) {
    // Update tab buttons
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelector(`.tab-btn[onclick="showTab('${tabName}')"]`).classList.add('active');

    // Update tab content
    document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
    document.getElementById(`tab-${tabName}`).classList.add('active');

    // Load data for the tab
    switch(tabName) {
        case 'balances':
            loadGeminiBalances();
            break;
        case 'trades':
            loadGeminiTrades();
            break;
        case 'transfers':
            loadGeminiTransfers();
            break;
        case 'orders':
            loadGeminiOrders();
            break;
        case 'volume':
            loadGeminiVolume();
            break;
    }
}

async function loadGeminiBalances() {
    const container = document.getElementById('gemini-balances-list');
    container.innerHTML = '<p class="loading">Loading balances...</p>';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/balances`);

        if (response.ok) {
            const data = await response.json();
            renderGeminiBalances(data.balances);
        } else {
            container.innerHTML = '<p class="error">Failed to load balances</p>';
        }
    } catch (error) {
        container.innerHTML = '<p class="error">Failed to load balances</p>';
    }
}

function renderGeminiBalances(balances) {
    const container = document.getElementById('gemini-balances-list');

    if (!balances || balances.length === 0) {
        container.innerHTML = '<p class="empty-state">No balances found</p>';
        return;
    }

    // Filter out zero balances
    const nonZeroBalances = balances.filter(b => parseFloat(b.amount) > 0 || parseFloat(b.available) > 0);

    if (nonZeroBalances.length === 0) {
        container.innerHTML = '<p class="empty-state">No balances found</p>';
        return;
    }

    container.innerHTML = `
        <table class="data-table">
            <thead>
                <tr>
                    <th>Currency</th>
                    <th>Total</th>
                    <th>Available</th>
                    <th>USD Value</th>
                </tr>
            </thead>
            <tbody>
                ${nonZeroBalances.map(b => `
                    <tr>
                        <td><strong>${b.currency}</strong></td>
                        <td>${formatNumber(b.amount)}</td>
                        <td>${formatNumber(b.available)}</td>
                        <td>${b.amountNotional ? formatCurrency(parseFloat(b.amountNotional)) : '-'}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

async function loadGeminiTrades() {
    const container = document.getElementById('gemini-trades-list');
    container.innerHTML = '<p class="loading">Loading trades...</p>';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/trades?limit=50`);

        if (response.ok) {
            const data = await response.json();
            renderGeminiTrades(data.trades);
        } else {
            container.innerHTML = '<p class="error">Failed to load trades</p>';
        }
    } catch (error) {
        container.innerHTML = '<p class="error">Failed to load trades</p>';
    }
}

function renderGeminiTrades(trades) {
    const container = document.getElementById('gemini-trades-list');

    if (!trades || trades.length === 0) {
        container.innerHTML = '<p class="empty-state">No trades found</p>';
        return;
    }

    container.innerHTML = `
        <table class="data-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Symbol</th>
                    <th>Type</th>
                    <th>Amount</th>
                    <th>Price</th>
                    <th>Fee</th>
                </tr>
            </thead>
            <tbody>
                ${trades.map(t => `
                    <tr>
                        <td>${formatDate(new Date(t.timestamp || t.timestampms))}</td>
                        <td>${t.symbol}</td>
                        <td class="${t.type === 'Buy' ? 'tx-buy' : 'tx-sell'}">${t.type}</td>
                        <td>${formatNumber(t.amount)}</td>
                        <td>${formatCurrency(parseFloat(t.price))}</td>
                        <td>${t.fee_amount} ${t.fee_currency}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

async function loadGeminiTransfers() {
    const container = document.getElementById('gemini-transfers-list');
    container.innerHTML = '<p class="loading">Loading transfers...</p>';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/transfers?limit=50`);

        if (response.ok) {
            const data = await response.json();
            renderGeminiTransfers(data.transfers);
        } else {
            container.innerHTML = '<p class="error">Failed to load transfers</p>';
        }
    } catch (error) {
        container.innerHTML = '<p class="error">Failed to load transfers</p>';
    }
}

function renderGeminiTransfers(transfers) {
    const container = document.getElementById('gemini-transfers-list');

    if (!transfers || transfers.length === 0) {
        container.innerHTML = '<p class="empty-state">No transfers found</p>';
        return;
    }

    container.innerHTML = `
        <table class="data-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Currency</th>
                    <th>Amount</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                ${transfers.map(t => `
                    <tr>
                        <td>${formatDate(new Date(t.timestamp || t.timestampms))}</td>
                        <td>${t.type}</td>
                        <td>${t.currency}</td>
                        <td>${formatNumber(t.amount)}</td>
                        <td><span class="badge badge-${t.status === 'Complete' ? 'success' : 'pending'}">${t.status}</span></td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

async function loadGeminiOrders() {
    const container = document.getElementById('gemini-orders-list');
    container.innerHTML = '<p class="loading">Loading orders...</p>';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/orders`);

        if (response.ok) {
            const data = await response.json();
            renderGeminiOrders(data.orders);
        } else {
            container.innerHTML = '<p class="error">Failed to load orders</p>';
        }
    } catch (error) {
        container.innerHTML = '<p class="error">Failed to load orders</p>';
    }
}

function renderGeminiOrders(orders) {
    const container = document.getElementById('gemini-orders-list');

    if (!orders || orders.length === 0) {
        container.innerHTML = '<p class="empty-state">No active orders</p>';
        return;
    }

    container.innerHTML = `
        <table class="data-table">
            <thead>
                <tr>
                    <th>Order ID</th>
                    <th>Symbol</th>
                    <th>Side</th>
                    <th>Type</th>
                    <th>Amount</th>
                    <th>Price</th>
                    <th>Remaining</th>
                </tr>
            </thead>
            <tbody>
                ${orders.map(o => `
                    <tr>
                        <td>${o.order_id}</td>
                        <td>${o.symbol}</td>
                        <td class="${o.side === 'buy' ? 'tx-buy' : 'tx-sell'}">${capitalizeFirst(o.side)}</td>
                        <td>${o.type}</td>
                        <td>${formatNumber(o.original_amount)}</td>
                        <td>${formatCurrency(parseFloat(o.price))}</td>
                        <td>${formatNumber(o.remaining_amount)}</td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
}

async function loadGeminiVolume() {
    const container = document.getElementById('gemini-volume-info');
    container.innerHTML = '<p class="loading">Loading volume...</p>';

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/volume`);

        if (response.ok) {
            const data = await response.json();
            renderGeminiVolume(data.volume);
        } else {
            container.innerHTML = '<p class="error">Failed to load volume</p>';
        }
    } catch (error) {
        container.innerHTML = '<p class="error">Failed to load volume</p>';
    }
}

function renderGeminiVolume(volume) {
    const container = document.getElementById('gemini-volume-info');

    if (!volume) {
        container.innerHTML = '<p class="empty-state">No volume data available</p>';
        return;
    }

    container.innerHTML = `
        <div class="volume-summary">
            <div class="volume-card">
                <h4>30-Day Trading Volume</h4>
                <p class="volume-value">${formatCurrency(parseFloat(volume.notional_30d_volume || 0))}</p>
            </div>
            <div class="volume-card">
                <h4>Maker Fee</h4>
                <p class="volume-value">${(parseFloat(volume.maker_fee_bps || 0) / 100).toFixed(2)}%</p>
            </div>
            <div class="volume-card">
                <h4>Taker Fee</h4>
                <p class="volume-value">${(parseFloat(volume.taker_fee_bps || 0) / 100).toFixed(2)}%</p>
            </div>
        </div>
    `;
}

// Sync Gemini data to portfolio
async function syncGeminiToPortfolio() {
    showToast('Syncing Gemini data to portfolio...', 'success');

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/sync`, {
            method: 'POST',
        });

        if (response.ok) {
            const data = await response.json();
            showToast(`Synced ${data.holdings_synced} holdings and ${data.transactions_synced} transactions!`, 'success');
            // Wait a moment for database to commit, then refresh dashboard
            setTimeout(async () => {
                await loadDashboardData();
            }, 500);
            return true;
        } else {
            const error = await response.json();
            showToast(error.detail || 'Sync failed', 'error');
            return false;
        }
    } catch (error) {
        console.error('Sync error:', error);
        showToast('Failed to sync Gemini data', 'error');
        return false;
    }
}

// Sync and close the Gemini details modal to show dashboard
async function syncAndClose() {
    const btn = document.getElementById('sync-portfolio-btn');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Syncing...';

    const success = await syncGeminiToPortfolio();

    btn.disabled = false;
    btn.innerHTML = `
        <svg width="16" height="16" viewBox="0 0 20 20" fill="currentColor" style="margin-right: 8px;">
            <path fill-rule="evenodd" d="M4 2a1 1 0 011 1v2.101a7.002 7.002 0 0111.601 2.566 1 1 0 11-1.885.666A5.002 5.002 0 005.999 7H9a1 1 0 010 2H4a1 1 0 01-1-1V3a1 1 0 011-1zm.008 9.057a1 1 0 011.276.61A5.002 5.002 0 0014.001 13H11a1 1 0 110-2h5a1 1 0 011 1v5a1 1 0 11-2 0v-2.101a7.002 7.002 0 01-11.601-2.566 1 1 0 01.61-1.276z" clip-rule="evenodd"/>
        </svg>
        Sync to Portfolio
    `;

    if (success) {
        hideGeminiDetailsModal();
    }
}

// Delete Gemini API Key
async function deleteGeminiApiKey(keyId) {
    if (!confirm('Are you sure you want to disconnect this Gemini API key?')) {
        return;
    }

    try {
        const response = await authFetch(`${GEMINI_API_SERVICE_URL}/v1/gemini/api-key/${keyId}`, {
            method: 'DELETE',
        });

        if (response.ok) {
            showToast('Gemini API key disconnected', 'success');
            loadDashboardData();
        } else {
            const error = await response.json();
            showToast(error.detail || 'Failed to disconnect', 'error');
        }
    } catch (error) {
        showToast('Failed to disconnect Gemini API key', 'error');
    }
}

// Account Actions
async function syncAccount(accountId) {
    showToast('Syncing account...', 'success');

    try {
        const response = await authFetch(`${INTEGRATION_SERVICE_URL}/v1/integrations/accounts/${accountId}/sync`, {
            method: 'POST',
        });

        if (response.ok) {
            showToast('Account synced successfully!', 'success');
            loadDashboardData();
        } else {
            const error = await response.json();
            showToast(error.detail || 'Sync failed', 'error');
        }
    } catch (error) {
        showToast('Failed to sync account', 'error');
    }
}

async function disconnectAccount(accountId) {
    if (!confirm('Are you sure you want to disconnect this account?')) {
        return;
    }

    try {
        const response = await authFetch(`${INTEGRATION_SERVICE_URL}/v1/integrations/accounts/${accountId}`, {
            method: 'DELETE',
        });

        if (response.ok) {
            showToast('Account disconnected', 'success');
            loadDashboardData();
        } else {
            const error = await response.json();
            showToast(error.detail || 'Failed to disconnect', 'error');
        }
    } catch (error) {
        showToast('Failed to disconnect account', 'error');
    }
}

// Utility Functions
function formatCurrency(value) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
    }).format(value);
}

function formatNumber(value) {
    const num = parseFloat(value);
    if (num >= 1) {
        return num.toLocaleString('en-US', { maximumFractionDigits: 4 });
    } else {
        return num.toLocaleString('en-US', { maximumFractionDigits: 8 });
    }
}

function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
    });
}

function capitalizeFirst(str) {
    if (!str) return '';
    return str.charAt(0).toUpperCase() + str.slice(1);
}

function showToast(message, type = 'success') {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = `toast ${type} show`;

    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}

// Close modal on outside click
document.getElementById('connect-modal').addEventListener('click', (e) => {
    if (e.target.id === 'connect-modal') {
        hideConnectModal();
    }
});

document.getElementById('gemini-api-modal').addEventListener('click', (e) => {
    if (e.target.id === 'gemini-api-modal') {
        hideGeminiApiKeyForm();
    }
});

document.getElementById('gemini-details-modal').addEventListener('click', (e) => {
    if (e.target.id === 'gemini-details-modal') {
        hideGeminiDetailsModal();
    }
});

// Handle keyboard events
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        hideConnectModal();
        hideGeminiApiKeyForm();
        hideGeminiDetailsModal();
    }
});
