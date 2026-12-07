/* Public runtime settings only. Never place credentials in this file. */
(function (root) {
  'use strict';
  root.FX_RUNTIME_CONFIG = Object.freeze({
    // Empty keeps the hosted PWA on its own origin. Native builds must set an HTTPS API origin.
    apiBaseUrl: ''
  });
})(typeof window !== 'undefined' ? window : globalThis);
