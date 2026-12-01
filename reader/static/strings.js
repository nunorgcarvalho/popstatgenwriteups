// Every phrase the reader itself says (design 1.2, principle 2). Nothing else in the interface
// writes words of its own: all other text on screen is the author's (the document, the
// glossary) or comes from verification records. `{n}`, `{id}` are filled in by the scripts.
window.PSGW_STRINGS = {
  // Card titles: the object's own name.
  equation: 'Equation ({n})',
  figure: 'Figure {n}',
  table: 'Table {n}',
  citation: '[{n}]',
  box: '[{id}]',

  // Controls.
  outline: 'Outline',
  cards: 'Cards',
  view: 'View',
  close: 'Close',
  clearAll: 'Clear all',
  back: 'Back to where you were',
  copyLink: 'Copy a link to this equation',
  linkCopied: 'Link copied',
  goTo: 'Go to it in the text',

  // Glossary cards.
  draft: 'draft',
  draftTitle: 'Definition drafted by an agent, awaiting the author’s review',
  otherForms: 'Also written',
  related: 'Related',

  // View menu.
  menuUnderlines: 'Glossary underlines',
  underlinesFirst: 'First in each section',
  underlinesAll: 'All',
  underlinesNone: 'None',
  menuMarkers: 'Status markers',
  on: 'On',
  off: 'Off',
  menuNotes: 'Author’s notes',
  shown: 'Shown',
  hidden: 'Hidden',
  menuChanges: 'Tracked changes',
  changesMarked: 'As in the PDF',
  changesAccepted: 'Accepted',
  menuTheme: 'Theme',
  themeSystem: 'System',
  themeLight: 'Light',
  themeDark: 'Dark',
};
