"""Offline contract tests for the only allowed provider and model."""
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from ai_model import ENDPOINT, MODEL, REVIEWED_F10, Muse, _valid


def response(answer, status='completed'):
    message = {'type': 'message', 'content': [{'type': 'output_text', 'text': json.dumps(answer)}]}
    return BytesIO(json.dumps({'status': status, 'output': [{'type': 'reasoning'}, message]}).encode())


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.client = Muse('test-secret')
        opener = patch('ai_model.urllib.request.build_opener')
        self.request = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def test_subscription_request_and_reuse(self):
        self.request.return_value = response({'t0': '开启DLSS', 't1': '着色器缓存'})
        self.assertEqual(self.client.translate('F10 设置名称', ['Enable DLSS', 'Shader cache']),
                         ['开启DLSS', '着色器缓存'])
        self.assertEqual(self.client.translate('VODKA launcher settings, labels', ['Shader cache']), ['着色器缓存'])
        self.request.assert_called_once()
        req = self.request.call_args.args[0]
        self.assertEqual(req.full_url, 'https://opencode.ai/inference/go/openai/v1/responses')
        self.assertEqual(req.get_header('Authorization'), 'Bearer test-secret')
        self.assertNotIn(b'test-secret', req.data)
        body = json.loads(req.data)
        self.assertEqual(body['model'], 'muse-ember-1.1-free')
        self.assertTrue(body['text']['format']['strict'])
        self.assertFalse(body['store'])
        self.assertNotIn('tools', body)

    def test_reviewed_f10_text_is_valid_and_only_exact_matches_skip_the_model(self):
        self.assertEqual(self.client.translate('F10 设置说明', list(REVIEWED_F10)), list(REVIEWED_F10.values()))
        self.request.assert_not_called()
        self.request.return_value = response({'t0': '帧变换范围限制'})
        result = self.client.translate('F10 设置名称', ['Frame Warp reach', 'Frame Warp reach limit'])
        self.assertEqual(result, ['帧变换最大旋转角度', '帧变换范围限制'])
        self.assertEqual(self.client.translations, 1)
        self.assertEqual(self.client.translate('VODKA launcher settings', ['Frame Warp reach']), result[:1])
        self.request.assert_called_once()

    def test_identifiers_and_numbers_are_checked(self):
        for bad in ('DLSS 2 开启 %d', '开启 3 %d', 'DLSS 3 开启 %s', 'DLSS 3 %d\n开',
                    'DLSS 3 %d 开 https://example.org', 'DLSS 3 %d on'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _valid('Enable DLSS 3 %d', bad)
        self.assertEqual(_valid('Enable DLSS 3 %d', '开启DLSS 3 %d'), '开启DLSS 3 %d')

    def test_retry_translation_preserves_placeholders(self):
        self.request.side_effect = [response({'t0': '多个条目'}), response({'t0': '%d 个条目'})]
        self.assertEqual(self.client.translate('F4', ['%d items']), ['%d 个条目'])
        self.assertEqual((self.client.calls, self.client.translations), (2, 1))

    def test_untrusted_answers(self):
        for reply in [response({'rows': [0]}, 'incomplete'), response({'rows': [1], 'code': 'ignored'}),
                      response({'rows': []}), response({'rows': [-1]}), response({'rows': [True]}),
                      response({'rows': [0, 0]}), response({'rows': [2]})]:
            self.request.return_value = reply
            with self.assertRaises(ValueError):
                self.client.choose('style.css', 'base', 'a', 'b')
        self.assertEqual(self.client.conflicts, 0)

    def test_no_key_budget_no_request(self):
        self.client.calls = 48
        for client in [Muse(None), self.client]:
            with self.assertRaises(RuntimeError):
                client.translate('F4', ['Open'])
        self.request.assert_not_called()

    @patch('ai_model.time.sleep')
    def test_transient_only_and_no_fallback(self, sleep):
        self.request.side_effect = [HTTPError(ENDPOINT, code, 'test-secret', {}, None) for code in (503, 429, 401)]
        with self.assertRaisesRegex(RuntimeError, '^OpenCode Go ' + MODEL + ' HTTP 401$'):
            self.client.translate('F4', ['Open'])
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(self.client.calls, 3)
        for call in self.request.call_args_list:
            self.assertEqual(json.loads(call.args[0].data)['model'], MODEL)
