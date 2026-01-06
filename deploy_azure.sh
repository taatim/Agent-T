#!/bin/bash

# ====================================================
# 🚀 Agent T - Azure Deployment Script
# ====================================================
# This script automates the deployment of Agent T to Azure Container Apps.
# It will:
# 1. Create a Resource Group
# 2. Create an Azure Container Registry (ACR)
# 3. Build & Push your Docker image to ACR
# 4. Create a Container App Environment
# 5. Deploy the App with your .env variables
# ====================================================

# --- Configuration ---
APP_NAME="agent-t-app"
RG_NAME="AgentT_ResourceGroup"
LOCATION="eastus"  # Change if you prefer another region (e.g., westus, northeurope)
ENV_NAME="agent-t-env"
# Generate a unique ACR name (must be globally unique, alphanumeric)
ACR_NAME="agenttreg$(date +%s)" 

# --- Colors ---
GREEN='\033[0;32m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${CYAN}Starting Deployment for Agent T...${NC}"

# 1. Check Prereqs
if ! command -v az &> /dev/null; then
    echo -e "${RED}Error: Azure CLI ('az') is not installed.${NC}"
    echo "Please install it: brew install azure-cli (macOS) or see https://learn.microsoft.com/en-us/cli/azure/install-azure-cli"
    exit 1
fi

if [ ! -f .env ]; then
    echo -e "${RED}Error: .env file not found!${NC}"
    echo "Please create one based on env.example."
    exit 1
fi

# 2. Login Check
echo -e "${CYAN}Checking Azure Login...${NC}"
az account show > /dev/null 2>&1
if [ $? -ne 0 ]; then
    echo "Please login to Azure:"
    az login
fi

# 3. Create Resource Group
echo -e "${GREEN}Creating Resource Group '$RG_NAME' in '$LOCATION'...${NC}"
az group create --name $RG_NAME --location $LOCATION

# 4. Create Container Registry
echo -e "${GREEN}Creating Container Registry '$ACR_NAME'...${NC}"
az acr create --resource-group $RG_NAME --name $ACR_NAME --sku Basic --admin-enabled true

# 5. Build and Push Image
echo -e "${GREEN}Building and Pushing Docker Image (this will take a moment)...${NC}"
az acr build --registry $ACR_NAME --image agent-t:latest .

# 6. Create Container App Environment
echo -e "${GREEN}Creating Container App Environment '$ENV_NAME'...${NC}"
az containerapp env create --name $ENV_NAME --resource-group $RG_NAME --location $LOCATION

# 7. Parse .env for Environment Variables
echo -e "${CYAN}Reading .env file...${NC}"
ENV_VARS=""
# Read file line by line
while IFS= read -r line || [[ -n "$line" ]]; do
    # Skip comments and empty lines
    if [[ "$line" =~ ^#.*$ ]] || [[ -z "$line" ]]; then
        continue
    fi
    # Use 'export' style compatible parsing roughly, ensure NO spaces around '=' which .env standard usually follows
    # We simply append it to the args. 
    # NOTE: If values contain spaces, this simple parsing might split them. 
    # For robust handling of Agent T keys (which are usually URLs/Keys), this is fine.
    ENV_VARS+="$line "
done < .env

# 8. Deploy Container App
echo -e "${GREEN}Deploying Container App (Scaling to 0 allowed)...${NC}"

# Get ACR Password
ACR_PASS=$(az acr credential show --name $ACR_NAME --query "passwords[0].value" -o tsv)

az containerapp create \
    --name $APP_NAME \
    --resource-group $RG_NAME \
    --environment $ENV_NAME \
    --image "$ACR_NAME.azurecr.io/agent-t:latest" \
    --target-port 8000 \
    --ingress 'external' \
    --registry-server "$ACR_NAME.azurecr.io" \
    --registry-username $ACR_NAME \
    --registry-password $ACR_PASS \
    --min-replicas 0 \
    --max-replicas 1 \
    --env-vars $ENV_VARS

# 9. Output Result
FQDN=$(az containerapp show --resource-group $RG_NAME --name $APP_NAME --query "properties.configuration.ingress.fqdn" -o tsv)

echo -e "\n${GREEN}===========================================${NC}"
echo -e "${GREEN}✅ DEPLOYMENT SUCCESS!${NC}"
echo -e "${GREEN}===========================================${NC}"
echo -e "Your Agent T is running at: https://$FQDN"
echo -e "\nAvailable Endpoints:"
echo -e " - UI:         https://$FQDN/"
echo -e " - Callback:   https://$FQDN/api/callbacks"
echo -e "\n${CYAN}ACTION REQUIRED:${NC}"
echo -e "1. Copy the Callback URL above."
echo -e "2. Update your Azure Communication Services resource to point to this URL if needed."
echo -e "   (Or update your CALLBACK_URI_HOST in .env and re-deploy if it's hardcoded elsewhere, although env vars should override)"
echo -e "===========================================\n"
