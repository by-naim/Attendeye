import test from 'node:test';
import assert from 'node:assert/strict';
import { errorText, isAuthFailure, retryHint } from '../src/api/client.js';

test('errorText reads string, object and validation-list details', () => {
  assert.equal(errorText({ response: { data: { detail: 'Plain' } } }), 'Plain');
  assert.equal(errorText({ response: { data: { detail: { code: 'ROLE_NOT_PERMITTED', message: 'Role not permitted' } } } }), 'Role not permitted');
  assert.equal(errorText({ response: { data: { detail: [{ loc: ['body', 'email'], msg: 'Invalid email' }] } } }), 'body.email: Invalid email');
});

test('403 and 429 codes do not log the user out', () => {
  for (const code of ['ROLE_NOT_PERMITTED', 'ACCOUNT_PENDING', 'ACCOUNT_REJECTED', 'RATE_LIMITED']) {
    assert.equal(isAuthFailure({ response: { status: code === 'RATE_LIMITED' ? 429 : 403, data: { detail: { code } } } }), false, code);
  }
});

test('retryHint turns Retry-After into words', () => {
  assert.equal(retryHint({ response: { status: 429, headers: { 'retry-after': '60' } } }), 'Try again in 60 seconds.');
  assert.equal(retryHint({ response: { status: 429, headers: { 'retry-after': '900' } } }), 'Try again in 15 minutes.');
  assert.equal(retryHint({ response: { status: 401, headers: {} } }), '');
  assert.equal(retryHint({ response: { status: 429, headers: { 'retry-after': 'soon' } } }), '');
  assert.equal(retryHint({}), '');
});
