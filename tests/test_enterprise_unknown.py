import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from samples.enterprise import __main__ as workflow
from samples.enterprise.holdout.__main__ import correct

class UnknownSourceContract(unittest.TestCase):
    def test_all_agents_preserve_raw_and_grade_sources(self):
        config = json.loads((Path(workflow.HERE) / 'holdout/office-v3/agents.json').read_text())
        index = Mock()
        index.search.return_value = ['SOP.md']
        index.docs = {'SOP.md': ('Evidence = supported', False)}
        image = Path(workflow.HERE) / 'holdout/field-v2/inputs/F17.jpg'
        for agent in config['agents']:
            for answer, source, expected in [('UNKNOWN', '', True), ('UNKNOWN', 'SOP.md', False), ('supported', 'SOP.md', True), ('supported', '', False)]:
                with self.subTest(agent=agent, answer=answer, source=source):
                    raw = json.dumps(dict(answer=answer, source=source))
                    def invoke(model, messages, trace, stage, spans, **kwargs):
                        if stage == 'describe_image':
                            return 'visible equipment'
                        self.assertIn('source an empty string', messages[0]['content'])
                        return raw
                    with patch.object(workflow, 'invoke', side_effect=invoke):
                        row = workflow.execute(config, index, (agent, 'Question?', 'query', str(image)), None)
                    self.assertEqual(row.get('raw'), raw)
                    self.assertEqual(row.get('source'), source)
                    self.assertEqual(correct({'answer': answer, 'source': '' if answer == 'UNKNOWN' else 'SOP.md'}, row), expected)
