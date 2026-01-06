---
description: Deploy Agent T to Azure Container Apps
---
# Azure Deployment

I have created an automated script to handle the deployment process.

## Prerequisites
1. **Azure CLI**: Must be installed (`brew install azure-cli`).
2. **Login**: Run `az login` if not already logged in.
3. **Configuration**: Ensure `.env` exists with your keys.

## Run the Deployment
Execute the following script from the root of the project:

```bash
./deploy_azure.sh
```

This script will:
1. Create a Resource Group `AgentT_ResourceGroup`.
2. Create an Azure Container Registry (ACR).
3. Build and Push the Docker image.
4. Create a Consumption-based Container App Environment.
5. Deploy the app with all `.env` variables injected.

## Post-Deployment
The script will output your **Public HTTPS URL**. 
You must update your **Azure Communication Services** generic callback to point to:
`https://<your-app-url>/api/callbacks`
