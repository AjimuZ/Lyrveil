// The route table of docs/frontend.md (Routes): every screen loads lazily; unknown paths go to the chat list.
import { Route, Routes } from '@angular/router';

import { TextKey } from './core/i18n/translator';
import { leaveWithConfirmation } from './features/characters/leave-guard';

/**
 * Returns a lazy route for a screen that a later phase delivers. `data.screen` is the catalog key of its title,
 * bound to the placeholder's `screen` input. Delivering a screen replaces only `loadComponent`.
 */
function unavailable(path: string, screen: TextKey): Route {
  return {
    path,
    loadComponent: () => import('./core/shell/unavailable-screen').then((module) => module.UnavailableScreen),
    data: { screen },
  };
}

/**
 * Returns the route of the Character Creator. It is left with a confirmation when the form holds unsaved changes
 * (docs/frontend.md, screen 3); the `id` segment, when the path has one, is bound to the screen's `id` input, and the
 * `importId` segment of `characters/import/:importId` to its `importId` input.
 */
function creator(path: string, screen: TextKey): Route {
  return {
    path,
    loadComponent: () =>
      import('./features/characters/character-creator-screen').then((module) => module.CharacterCreatorScreen),
    canDeactivate: [leaveWithConfirmation],
    data: { screen },
  };
}

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'chats' },
  // The chats layout keeps the list beside its child from 900 px (ADR 0057). Its children are the placeholder pane and
  // the conversation. The conversation's own children are componentless: `''` is the chat and `details` its details
  // (P13.9), so moving between the two keeps the same conversation screen mounted, with its live store, draft and scroll
  // position. Below 640 px `details` is a page that hides the chat; wider screens dock the details or open them in a
  // drawer, and give the URL back to `/chats/:conversationId`.
  {
    path: 'chats',
    loadComponent: () => import('./features/chats/chats-layout').then((module) => module.ChatsLayout),
    data: { screen: 'screen.chats' satisfies TextKey },
    children: [
      {
        path: '',
        loadComponent: () => import('./features/chats/chat-placeholder').then((module) => module.ChatPlaceholder),
        data: { screen: 'screen.chats' satisfies TextKey },
      },
      {
        path: ':conversationId',
        loadComponent: () =>
          import('./features/conversation/conversation-screen').then((module) => module.ConversationScreen),
        data: { screen: 'screen.conversation' satisfies TextKey },
        children: [
          { path: '', children: [] },
          { path: 'details', data: { screen: 'screen.conversationDetails' satisfies TextKey }, children: [] },
        ],
      },
    ],
  },
  {
    path: 'characters',
    loadComponent: () => import('./features/characters/characters-screen').then((module) => module.CharactersScreen),
    data: { screen: 'screen.characters' satisfies TextKey },
  },
  creator('characters/new', 'screen.characterNew'),
  creator('characters/import/:importId', 'screen.characterImport'),
  {
    path: 'characters/:id',
    loadComponent: () =>
      import('./features/characters/character-profile-screen').then((module) => module.CharacterProfileScreen),
    data: { screen: 'screen.characterProfile' satisfies TextKey },
  },
  creator('characters/:id/edit', 'screen.characterEdit'),
  {
    path: 'characters/:id/memory',
    loadComponent: () =>
      import('./features/memory/memory-studio-screen').then((module) => module.MemoryStudioScreen),
    data: { screen: 'screen.characterMemory' satisfies TextKey },
  },
  {
    path: 'characters/:id/lore',
    loadComponent: () =>
      import('./features/lore/character-lore-screen').then((module) => module.CharacterLoreScreen),
    data: { screen: 'screen.characterLore' satisfies TextKey },
  },
  {
    path: 'gallery',
    loadComponent: () => import('./features/gallery/gallery-screen').then((module) => module.GalleryScreen),
    data: { screen: 'screen.gallery' satisfies TextKey },
  },
  {
    path: 'scenarios',
    loadComponent: () => import('./features/scenarios/scenarios-screen').then((module) => module.ScenariosScreen),
    data: { screen: 'screen.scenarios' satisfies TextKey },
  },
  {
    path: 'worlds',
    loadComponent: () => import('./features/lore/worlds-screen').then((module) => module.WorldsScreen),
    data: { screen: 'screen.worlds' satisfies TextKey },
  },
  {
    path: 'worlds/:id',
    loadComponent: () => import('./features/lore/world-screen').then((module) => module.WorldScreen),
    data: { screen: 'screen.world' satisfies TextKey },
  },
  {
    path: 'settings',
    loadComponent: () => import('./features/settings/settings-screen').then((module) => module.SettingsScreen),
    data: { screen: 'screen.settings' satisfies TextKey },
  },
  {
    path: 'settings/models',
    loadComponent: () =>
      import('./features/models/model-settings-screen').then((module) => module.ModelSettingsScreen),
    data: { screen: 'screen.settingsModels' satisfies TextKey },
  },
  {
    path: 'settings/resources',
    loadComponent: () => import('./features/resources/resources-screen').then((module) => module.ResourcesScreen),
    data: { screen: 'screen.settingsResources' satisfies TextKey },
  },
  {
    path: 'settings/personas',
    loadComponent: () => import('./features/personas/personas-screen').then((module) => module.PersonasScreen),
    data: { screen: 'screen.settingsPersonas' satisfies TextKey },
  },
  unavailable('settings/data', 'screen.settingsData'),
  { path: '**', redirectTo: 'chats' },
];
