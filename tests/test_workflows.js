const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const exportsByName = Object.fromEntries([
  'Refine Task', 'Build Task', 'Collect Results', 'Track Pull Requests',
].map(name => [name, JSON.parse(fs.readFileSync(
  path.join(__dirname, '..', 'workflows', name + '.json'), 'utf8',
))]));

const config = {
  ownerLogin: 'owner', factoryLogin: 'factory', repository: 'owner/project',
  base: 'main', mode: 'manual',
};
const node = (workflow, name) => exportsByName[workflow].nodes.find(entry => entry.name === name);
const item = json => ({json});
const issue = (number, state, login = 'owner') => ({
  number, title: 'Task ' + number, body: '', state: 'open',
  labels: [{name: state}, {name: 'chess'}], user: {login},
});
const comment = (id, body, login = 'owner') => ({id, body, user: {login}});

function execute(workflow, name, items, otherNodes = {}) {
  const script = new Function('$input', '$', node(workflow, name).parameters.jsCode);
  const helpers = {'Factory Settings': {first: () => item(config)}, ...otherNodes};
  return script({all: () => items, first: () => items[0]}, name => helpers[name]);
}

test('exports are inactive, connected, and their Code scripts and expressions compile', () => {
  for (const workflow of Object.values(exportsByName)) {
    assert.equal(workflow.active, false);
    assert.ok(workflow.nodes.some(entry => entry.type.endsWith('.scheduleTrigger')));
    const names = new Set(workflow.nodes.map(entry => entry.name));
    assert.equal(names.size, workflow.nodes.length);
    for (const [source, outputs] of Object.entries(workflow.connections)) {
      assert.ok(names.has(source));
      for (const target of outputs.main.flat()) assert.ok(names.has(target.node));
    }
    for (const entry of workflow.nodes) {
      assert.equal(entry.credentials, undefined);
      const {jsCode, url, jsonBody} = entry.parameters;
      if (jsCode) assert.doesNotThrow(() => new Function(jsCode));
      for (const expression of [url, jsonBody].filter(Boolean)) {
        const code = expression.slice(3, -2);
        assert.doesNotThrow(() => new Function('return (' + code + ')'));
      }
      if (entry.parameters.options?.pagination) {
        assert.equal(entry.parameters.options.pagination.pagination.parameters.parameters[0].type, 'qs');
      }
    }
  }
});

test('refinement keeps empty and paginated histories attached to their own issues', () => {
  const issues = [issue(1, 'Ideas'), issue(2, 'Ready for approval')];
  const comments = [[], [comment(7, '<!-- factory-specification after=0 -->', 'factory')], [
    comment(8, 'Feedback: blue'),
  ]].map(body => item({body}));
  const contexts = {itemMatching: index => item({issue: issues[index ? 1 : 0]})};
  const grouped = execute('Refine Task', 'Group Comments', comments, {
    'Select Refinement and Waiting Issues': contexts,
  });
  const result = execute('Refine Task', 'Decide Refinement or Resume', grouped);
  assert.deepEqual(grouped.map(row => row.json.comments.length), [0, 2]);
  assert.equal(result[0].json.prompt.includes('blue'), false);
  assert.match(result[1].json.prompt, /Feedback: blue/);
  assert.equal(result[1].json.cutoff, 8);
  assert.deepEqual(result[1].json.labels, ['chess', 'Refining']);
  const filtered = execute('Refine Task', 'Select Refine', [
    item({action: 'resume'}), result[1],
  ]);
  assert.deepEqual(filtered[0].pairedItem, {item: 1});
});

test('only new owner feedback and answers drive refinement and resume', () => {
  const previous = comment(20, '<!-- factory-specification after=18 -->', 'factory');
  const question = comment(30, '<!-- factory-build 123a question -->', 'factory');
  const result = execute('Refine Task', 'Decide Refinement or Resume', [
    item({issue: issue(1, 'Ready for approval'), comments: [
      previous, comment(18, 'Feedback: old'), comment(21, 'Feedback: stranger', 'other'),
    ]}),
    item({issue: issue(2, 'Waiting for you'), comments: [
      question, comment(29, 'Answer: old'), comment(32, 'Answer: stranger', 'other'),
    ]}),
    item({issue: issue(3, 'Waiting for you'), comments: [question, comment(31, 'Answer: blue')]}),
    item({issue: issue(4, 'Refining'), comments: [previous]}),
  ]);
  assert.deepEqual(result.map(row => [row.json.issue.number, row.json.action]), [[3, 'resume'], [4, 'finish']]);
  assert.deepEqual(result[0].json.labels, ['chess', 'Approved']);
});

test('manual dispatch selects one owner-authored issue and waits while it builds', () => {
  const ready = item({body: [issue(8, 'Approved', 'other'), issue(7, 'Approved'), issue(5, 'Approved')]});
  assert.equal(execute('Build Task', 'Choose One Issue', [ready])[0].json.issue.number, 5);
  ready.json.body.push(issue(2, 'Building'));
  assert.deepEqual(execute('Build Task', 'Choose One Issue', [ready]), []);
});

test('collection routes done, questions and failures to human-reviewable states', () => {
  for (const [status, label] of [['done', 'Your QA'], ['question', 'Waiting for you'], ['stuck', 'Stuck']]) {
    const build = {id: '123a', issue: 1, status, message: 'Result'};
    const rows = execute('Collect Results', 'Route Result', [item(issue(1, 'Building'))], {
      'Select Finished Result': {first: () => item({build})},
    });
    assert.equal(rows[0].json.action, status);
    assert.deepEqual(rows[0].json.labels, ['chess', label]);
  }
});

test('collection identifies comments already posted for the same result', () => {
  const build = {id: '123a', issue: 1, status: 'question', message: 'Which color?'};
  const marker = '<!-- factory-build 123a question -->';
  for (const [login, expected] of [['factory', true], ['owner', false]]) {
    const result = execute('Collect Results', 'Check for Existing Result Comment', [
      item({build, comments: [comment(10, marker, login)]}),
    ]);
    assert.equal(result[0].json.existing, expected);
    assert.match(result[0].json.body, /Answer:/);
  }
});

test('tracking advances matching open and merged PRs while leaving closed unmerged PRs in QA', () => {
  const pr = {base: {ref: 'main'}, head: {repo: {full_name: 'owner/project'}}};
  const tracked = execute('Track Pull Requests', 'Choose QA or Done', [
    item({issue: issue(1, 'Building'), pulls: [{...pr, state: 'open'}]}),
    item({issue: issue(2, 'Your QA'), pulls: [{...pr, state: 'closed', merged_at: 'timestamp'}]}),
    item({issue: issue(3, 'Your QA'), pulls: [{...pr, state: 'closed', merged_at: null}]}),
  ]);
  assert.deepEqual(tracked.map(row => row.json.labels), [['chess', 'Your QA'], ['chess', 'Done']]);
});
