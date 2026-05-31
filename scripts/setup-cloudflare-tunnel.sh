#!/bin/bash
# Cloudflare Named Tunnel Setup for Altrion Backend (Gemini OAuth)
# This creates a PERSISTENT tunnel URL required for OAuth callback registration

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENV_FILE="$PROJECT_ROOT/.env"
TUNNEL_NAME="altrion-integration"

echo "=============================================="
echo "Cloudflare Named Tunnel Setup for Altrion"
echo "=============================================="
echo ""
echo "This script sets up a PERSISTENT tunnel URL"
echo "required for Gemini OAuth callback registration."
echo ""

# Check if cloudflared is installed
if ! command -v cloudflared &> /dev/null; then
    echo "ERROR: cloudflared is not installed."
    echo ""
    echo "Install with Homebrew (macOS):"
    echo "  brew install cloudflared"
    echo ""
    echo "Or download from:"
    echo "  https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/"
    echo ""
    exit 1
fi

echo "cloudflared version: $(cloudflared --version)"
echo ""

# Check if already logged in
echo "Checking Cloudflare authentication..."
if ! cloudflared tunnel list &> /dev/null 2>&1; then
    echo ""
    echo "You need to login to Cloudflare first."
    echo "This will open a browser window for authentication."
    echo ""
    read -p "Press Enter to continue with login..."
    cloudflared login
    echo ""
    echo "Login successful!"
fi

echo ""
echo "=============================================="
echo "Tunnel Configuration"
echo "=============================================="
echo ""

# Check if tunnel already exists
if cloudflared tunnel list 2>/dev/null | grep -q "$TUNNEL_NAME"; then
    echo "Tunnel '$TUNNEL_NAME' already exists."
    TUNNEL_ID=$(cloudflared tunnel list 2>/dev/null | grep "$TUNNEL_NAME" | awk '{print $1}')
    echo "Tunnel ID: $TUNNEL_ID"
else
    echo "Creating new tunnel: $TUNNEL_NAME"
    cloudflared tunnel create "$TUNNEL_NAME"
    TUNNEL_ID=$(cloudflared tunnel list 2>/dev/null | grep "$TUNNEL_NAME" | awk '{print $1}')
    echo ""
    echo "Tunnel created successfully!"
    echo "Tunnel ID: $TUNNEL_ID"
fi

echo ""
echo "=============================================="
echo "DNS Configuration Required"
echo "=============================================="
echo ""
echo "You need to create a DNS record for your tunnel."
echo ""
echo "Option 1: If you have a domain in Cloudflare:"
echo "  cloudflared tunnel route dns $TUNNEL_NAME api-integration.YOUR-DOMAIN.com"
echo ""
echo "Option 2: Use Cloudflare Zero Trust dashboard:"
echo "  1. Go to: https://one.dash.cloudflare.com/"
echo "  2. Navigate to: Networks > Tunnels"
echo "  3. Click on your tunnel: $TUNNEL_NAME"
echo "  4. Add a public hostname (e.g., altrion-api.YOUR-DOMAIN.com)"
echo "  5. Set Service to: http://localhost:8002"
echo ""

read -p "Enter your tunnel hostname (e.g., altrion-api.example.com): " TUNNEL_HOSTNAME

if [ -z "$TUNNEL_HOSTNAME" ]; then
    echo "No hostname provided. Exiting."
    exit 1
fi

# Create config file
CONFIG_DIR="$HOME/.cloudflared"
CONFIG_FILE="$CONFIG_DIR/config-altrion.yml"

echo ""
echo "Creating tunnel configuration file..."

cat > "$CONFIG_FILE" << EOF
# Cloudflare Tunnel Configuration for Altrion Integration Service
# Run with: cloudflared tunnel --config $CONFIG_FILE run

tunnel: $TUNNEL_ID
credentials-file: $CONFIG_DIR/${TUNNEL_ID}.json

ingress:
  # Integration Service (OAuth callback)
  - hostname: $TUNNEL_HOSTNAME
    service: http://localhost:8002
  # Catch-all (required)
  - service: http_status:404
EOF

echo "Configuration saved to: $CONFIG_FILE"

# Calculate callback URL
CALLBACK_URL="https://${TUNNEL_HOSTNAME}/v1/integrations/gemini/callback"

echo ""
echo "=============================================="
echo "IMPORTANT: Update Gemini OAuth Settings"
echo "=============================================="
echo ""
echo "Your callback URL is:"
echo ""
echo "  $CALLBACK_URL"
echo ""
echo "You MUST register this URL in Gemini:"
echo "  1. Go to: https://exchange.gemini.com/settings/api"
echo "  2. Edit your OAuth application"
echo "  3. Set 'Redirect URI' to: $CALLBACK_URL"
echo "  4. Save changes"
echo ""

# Update .env file
read -p "Update .env file with this callback URL? (y/n): " UPDATE_ENV
if [ "$UPDATE_ENV" = "y" ] || [ "$UPDATE_ENV" = "Y" ]; then
    # Backup .env
    cp "$ENV_FILE" "$ENV_FILE.backup.$(date +%Y%m%d_%H%M%S)"

    # Update GEMINI_REDIRECT_URI
    if grep -q "^GEMINI_REDIRECT_URI=" "$ENV_FILE"; then
        sed -i '' "s|^GEMINI_REDIRECT_URI=.*|GEMINI_REDIRECT_URI=${CALLBACK_URL}|" "$ENV_FILE"
    else
        echo "GEMINI_REDIRECT_URI=${CALLBACK_URL}" >> "$ENV_FILE"
    fi

    echo ""
    echo ".env file updated!"
fi

echo ""
echo "=============================================="
echo "How to Run the Tunnel"
echo "=============================================="
echo ""
echo "Start the tunnel with:"
echo ""
echo "  cloudflared tunnel --config $CONFIG_FILE run"
echo ""
echo "Or run in background:"
echo ""
echo "  cloudflared tunnel --config $CONFIG_FILE run &"
echo ""
echo "=============================================="
echo "Setup Complete!"
echo "=============================================="
echo ""
echo "Summary:"
echo "  Tunnel Name: $TUNNEL_NAME"
echo "  Tunnel ID: $TUNNEL_ID"
echo "  Hostname: $TUNNEL_HOSTNAME"
echo "  Callback URL: $CALLBACK_URL"
echo "  Config File: $CONFIG_FILE"
echo ""
echo "Next steps:"
echo "  1. Register callback URL in Gemini OAuth settings"
echo "  2. Start the tunnel: cloudflared tunnel --config $CONFIG_FILE run"
echo "  3. Start integration service: cd services/integration-service && python -m app.main"
echo "  4. Open frontend: integrations.html"
echo ""
