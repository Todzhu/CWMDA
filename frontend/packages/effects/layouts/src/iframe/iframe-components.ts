import type { Component, InjectionKey } from 'vue';

// Apps can supply an authenticated container while keeping the iframe in the DOM.
export const IFRAME_COMPONENTS_KEY: InjectionKey<Record<string, Component>> =
  Symbol('iframe-components');
