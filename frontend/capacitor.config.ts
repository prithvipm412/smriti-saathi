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
    SystemBars: {
      // 'css' (the default) is 'native' plus a script that sets --safe-area-inset-*
      // on document.documentElement whenever insets change. On cold start that fires
      // before the page has a document element and logs "Error injecting safe area
      // CSS: ... reading 'style'". Our styles only use env(safe-area-inset-*), which
      // 'native' still provides (edge-to-edge with viewport-fit=cover on WebView >= 140,
      // native padding below that), so nothing reads the injected variables.
      insetsHandling: 'native',
    },
  },
};

export default config;
