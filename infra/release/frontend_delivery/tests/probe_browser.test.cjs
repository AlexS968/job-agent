'use strict';

const assert = require('node:assert/strict');
const {test} = require('node:test');
const {selectInterestedDecision} = require('../probe_browser.cjs');

for (const client of ['React', 'embedded']) {
  test(client + ' selects INTERESTED in the editor even when the list filter comes first', () => {
    const changes = [];
    function field(name, value) {
      return {value, offsetWidth: 100, options: [{value}, {value: 'INTERESTED'}],
        dispatchEvent: event => changes.push([name, event.type, event.bubbles])};
    }
    const filter = field('Owner decision', 'ALL');
    const editor = field('Decision', '');
    const headings = [
      {textContent: 'Vacancy filters', closest: () => ({querySelectorAll: () => [filter]})},
      {textContent: 'Your decision', closest: tag => {
        assert.equal(tag, 'section');
        return {querySelectorAll: () => {
          assert.equal(editor.offsetWidth > 0, true);
          return [editor];
        }};
      }}
    ];
    const document = {querySelectorAll: selector => selector === 'h3' ? headings : [filter, editor]};

    assert.equal(selectInterestedDecision(document, Event), true);
    assert.equal(filter.value, 'ALL');
    assert.equal(editor.value, 'INTERESTED');
    assert.deepEqual(changes, [['Decision', 'change', true]]);
  });
}
