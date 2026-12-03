/** 默认构建只启用演示。私有联调包通过显式构建开关开放会话连接入口，不包含任何密钥。 */
export const appConfig = {
  privateTest: import.meta.env.VITE_PRIVATE_TEST_MODE === 'true',
  requestTimeout: 15000,
  build: import.meta.env.VITE_BUILD_COMMIT || 'development',
}
