import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'org.smritisaathi.app',
  appName: 'Smriti Saathi',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
  },
  plugins: {
    SplashScreen: {
      // The app will dismiss the splash once its first screen is ready.
      launchAutoHide: false,
    },
  },
};

export default config;
