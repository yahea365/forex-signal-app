const { defineConfig } = require('@playwright/test');
module.exports = defineConfig({
  testDir: './tests',
  reporter: [['list'], ['junit', { outputFile: 'test-results/junit.xml' }]],
  workers: 1,
  timeout: 45000,
  use: { headless: true, viewport: { width: 390, height: 844 } },
  webServer: {
    command: 'python3 -m http.server 4173 --directory ../app/src/main/assets',
    url: 'http://127.0.0.1:4173/index.html',
    reuseExistingServer: !process.env.CI,
    timeout: 15000
  }
});
