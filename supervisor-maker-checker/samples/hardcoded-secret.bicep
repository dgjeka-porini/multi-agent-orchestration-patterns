param location string = resourceGroup().location
param adminPassword string = 'NeverDoThisInBicep123!'

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: 'broken-secret-demo'
  location: location
  properties: {
    publicNetworkAccess: 'Enabled'
    httpsOnly: true
  }
}

