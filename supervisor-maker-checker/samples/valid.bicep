param location string = resourceGroup().location
param skuName string = 'B1'

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: 'kv-maker-checker-demo'
  location: location
  properties: {
    tenantId: tenant().tenantId
    enableRbacAuthorization: true
    publicNetworkAccess: 'Disabled'
    sku: {
      family: 'A'
      name: 'standard'
    }
  }
}

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: 'app-maker-checker-demo'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    httpsOnly: true
    publicNetworkAccess: 'Enabled'
    siteConfig: {
      minTlsVersion: '1.2'
    }
    serverFarmId: plan.id
  }
}

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: 'plan-maker-checker-demo'
  location: location
  sku: {
    name: skuName
  }
}

