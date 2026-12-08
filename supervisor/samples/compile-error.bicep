param location string = resourceGroup().location

resource broken 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: 'broken-demo'
  location: location
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    unsupportedProperty: true
  }
}
