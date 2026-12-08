"""OCI registry identities and exact-release publication recovery; no live AWS calls."""
import copy
import os
import py_compile
import subprocess
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from botocore.stub import Stubber
from infra.release.core import digest, encoded, ReleaseError
from infra.release.controller import Controller
from infra.release.recover_publication import recover
from infra.release.tests.test_controller import client
from infra.release.tests.test_release_flow import MemoryStore

OCI_IMAGE = 'application/vnd.oci.image.manifest.v1+json'
OCI_INDEX = 'application/vnd.oci.image.index.v1+json'
DOCKER_IMAGE = 'application/vnd.docker.distribution.manifest.v2+json'
DOCKER_INDEX = 'application/vnd.docker.distribution.manifest.list.v2+json'
CONFIG = 'sha256:'+'1'*64
REVISION = 'a'*40
CONTROLLER = 'c'*40


def image(media=OCI_IMAGE, config=CONFIG):
    return {'schemaVersion':2,'mediaType':media,'config':{'mediaType':'application/vnd.oci.image.config.v1+json','digest':config,'size':10},'layers':[]}


def descriptor(manifest, architecture='amd64', os='linux'):
    raw=encoded(manifest)
    return {'mediaType':manifest['mediaType'],'digest':'sha256:'+digest(raw),'size':len(raw),
            'platform':{'os':os,'architecture':architecture}}


def index(manifest, media=OCI_INDEX):
    return {'schemaVersion':2,'mediaType':media,'manifests':[descriptor(manifest),
        {'mediaType':OCI_IMAGE,'digest':'sha256:'+'8'*64,'size':10,
         'platform':{'os':'unknown','architecture':'unknown'}}]}


class RegistryTest(unittest.TestCase):
    def controller(self):
        c=Controller.__new__(Controller);c.revision=REVISION
        c.command=Mock(side_effect=AssertionError('No push/load/build command is allowed'))
        ecr=client('ecr');c.client=Mock(return_value=ecr)
        return c,ecr

    def reply(self,stub,manifest,expected=None,raw=None,returned=None):
        raw=raw or encoded(manifest).decode();expected=expected or 'sha256:'+digest(raw.encode())
        stub.add_response('batch_get_image',{'images':[{'imageId':{'imageDigest':returned or expected},
            'imageManifest':raw}], 'failures':[]},
            {'repositoryName':'job-agent-p5a','imageIds':[{'imageDigest':expected}]})

    def registry(self,stub,manifest):
        sha='sha256:'+digest(encoded(manifest))
        stub.add_response('describe_images',{'imageDetails':[{'imageDigest':sha}]},
            {'repositoryName':'job-agent-p5a','imageIds':[{'imageTag':'release-'+REVISION}]})
        self.reply(stub,manifest,sha)
        return sha

    def test_existing_oci_index_matches_containerd_id_and_publish_reuses_platform_image(self):
        c,ecr=self.controller();child=image();root=index(child);root_digest='sha256:'+digest(encoded(root))
        with Stubber(ecr) as stub:
            self.registry(stub,root);self.reply(stub,child)
            result=c.publish({'image_id':root_digest})
            self.assertEqual(root_digest,result['image_id']);self.assertEqual(root_digest,result['registry_digest'])
            self.assertEqual(descriptor(child)['digest'],result['digest'])
            self.assertEqual(CONFIG,result['config_digest'])
            self.assertNotEqual(result['registry_digest'],result['digest'])
            c.command.assert_not_called();stub.assert_no_pending_responses()

    def test_classic_and_containerd_single_image_ids(self):
        for media in (OCI_IMAGE,DOCKER_IMAGE):
            manifest=image(media)
            for identity in (CONFIG,'sha256:'+digest(encoded(manifest))):
                with self.subTest(media=media,identity=identity):
                    c,ecr=self.controller()
                    with Stubber(ecr) as stub:
                        published=self.registry(stub,manifest)
                        self.assertEqual(published,c.published_image(identity)['digest'])
                        stub.assert_no_pending_responses()

    def test_docker_manifest_list_accepts_classic_config_id(self):
        c,ecr=self.controller();child=image(DOCKER_IMAGE)
        with Stubber(ecr) as stub:
            self.registry(stub,index(child,DOCKER_INDEX));self.reply(stub,child)
            self.assertEqual(descriptor(child)['digest'],c.published_image(CONFIG)['digest'])

    def test_index_accepts_exact_platform_manifest_id(self):
        c,ecr=self.controller();child=image()
        with Stubber(ecr) as stub:
            self.registry(stub,index(child));self.reply(stub,child)
            self.assertEqual(descriptor(child)['digest'],c.published_image(descriptor(child)['digest'])['digest'])

    def test_real_identity_conflict_remains_blocking(self):
        for manifest in (image(),index(image())):
            c,ecr=self.controller()
            with Stubber(ecr) as stub:
                self.registry(stub,manifest)
                if 'manifests' in manifest:self.reply(stub,image())
                with self.assertRaisesRegex(ReleaseError,'IMMUTABLE_TAG_CONFLICT'):
                    c.published_image('sha256:'+'9'*64)
                c.command.assert_not_called()

    def test_missing_duplicate_and_unsupported_platforms_fail_without_child_read(self):
        for platform in ('missing','duplicate','arm-only','unsupported-child'):
            root=index(image())
            if platform=='missing':root['manifests']=[]
            elif platform=='duplicate':root['manifests'].append(copy.deepcopy(root['manifests'][0]))
            elif platform=='arm-only':root['manifests'][0]['platform']['architecture']='arm64'
            else:root['manifests'][0]['mediaType']=OCI_INDEX
            c,ecr=self.controller()
            with self.subTest(platform=platform),Stubber(ecr) as stub:
                identity=self.registry(stub,root)
                with self.assertRaisesRegex(ReleaseError,'REGISTRY_PLATFORM|REGISTRY_MANIFEST_UNSUPPORTED'):
                    c.published_image(identity)
                stub.assert_no_pending_responses()

    def test_manifest_digest_and_response_identity_are_verified(self):
        for bad in ('bytes','returned-digest'):
            c,ecr=self.controller();manifest=image();sha='sha256:'+digest(encoded(manifest))
            with self.subTest(bad=bad),Stubber(ecr) as stub:
                stub.add_response('describe_images',{'imageDetails':[{'imageDigest':sha}]},
                    {'repositoryName':'job-agent-p5a','imageIds':[{'imageTag':'release-'+REVISION}]})
                self.reply(stub,manifest,expected=sha,
                    raw=encoded(image(config='sha256:'+'2'*64)).decode() if bad=='bytes' else None,
                    returned='sha256:'+'3'*64 if bad=='returned-digest' else None)
                with self.assertRaisesRegex(ReleaseError,'REGISTRY_MANIFEST_DIGEST_MISMATCH'):
                    c.published_image(CONFIG)

    def test_missing_platform_manifest_stays_unresolved(self):
        c,ecr=self.controller();root=index(image())
        with Stubber(ecr) as stub:
            identity=self.registry(stub,root)
            stub.add_response('batch_get_image',{'images':[],'failures':[{'imageId':{'imageDigest':root['manifests'][0]['digest']},
                'failureCode':'ImageNotFound','failureReason':'synthetic missing image'}]},
                {'repositoryName':'job-agent-p5a','imageIds':[{'imageDigest':root['manifests'][0]['digest']}]})
            with self.assertRaisesRegex(ReleaseError,'REGISTRY_RESULT_UNKNOWN'):c.published_image(identity)
            c.command.assert_not_called()

    def test_absent_tag_is_not_claimed_published(self):
        c,ecr=self.controller()
        with Stubber(ecr) as stub:
            stub.add_client_error('describe_images','ImageNotFoundException',http_status_code=400,
                expected_params={'repositoryName':'job-agent-p5a','imageIds':[{'imageTag':'release-'+REVISION}]})
            self.assertIsNone(c.published_image(CONFIG))


class PublicationRecoveryTest(unittest.TestCase):
    def controller(self,directory):
        c=Controller.__new__(Controller);c.revision=REVISION;c.ci_run=42;c.token='synthetic'
        c.store=MemoryStore();c.store.acquire(REVISION)
        c.state={'revision':REVISION,'phase':'preparing','operations':{'publish':{'status':'intent','runner_run':'17'}}}
        c.etag=c.store.record(REVISION,c.state)
        candidate={'revision':REVISION,'ci_run':42,'image_id':CONFIG,'files':{'java-image.tar':'0'*64}}
        c.store.put(c.remote('candidate.json'),encoded(candidate))
        c.published_image=Mock(return_value={'digest':'sha256:'+'4'*64,'image_id':CONFIG,
            'registry_digest':'sha256:'+'5'*64,'config_digest':CONFIG})
        c.command=Mock(side_effect=AssertionError('No external mutation command'))
        return c

    def test_exact_intent_reconciliation_and_ordinary_old_controller_prepare_skip_republication(self):
        with tempfile.TemporaryDirectory() as d:
            c=self.controller(d)
            with patch('infra.release.controller.github',return_value={'status':'completed','head_sha':REVISION}):
                result=c.reconcile_publication(CONTROLLER,99)
                again=c.reconcile_publication(CONTROLLER,99)
            self.assertEqual(result,again);self.assertEqual('preparing',c.state['phase'])
            self.assertEqual(REVISION,c.store.json('active.json')[0]['release'])
            c.publish=Mock(side_effect=AssertionError('No second push'))
            c.published_image=Mock(side_effect=AssertionError('Old controller must skip reconciliation'))
            # This is the unchanged operation() path used by the original workflow.
            self.assertEqual(result,c.operation('publish',lambda:c.publish({}),lambda op:c.published_image(CONFIG)))
            c.publish.assert_not_called();c.published_image.assert_not_called();c.command.assert_not_called()
            audit=c.state['publication_reconciliation']
            self.assertEqual(CONTROLLER,audit['controller_revision']);self.assertEqual(99,audit['controller_ci_run'])

    def test_live_runner_missing_image_conflict_or_other_operation_never_writes(self):
        for bad in ('live','wrong-run-revision','absent','conflict','plan','phase','lock','candidate'):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as d:
                c=self.controller(d);run={'status':'completed','head_sha':REVISION}
                if bad=='live':run['status']='in_progress'
                elif bad=='wrong-run-revision':run['head_sha']='b'*40
                elif bad=='absent':c.published_image.return_value=None
                elif bad=='conflict':c.published_image.side_effect=ReleaseError('IMMUTABLE_TAG_CONFLICT')
                elif bad=='plan':c.state['operations']['plan']={'status':'intent'}
                elif bad=='phase':c.state['phase']='deploying'
                elif bad=='lock':c.store.put('active.json',encoded({'release':'b'*40}))
                elif bad=='candidate':c.ci_run=43
                c.checkpoint=Mock(side_effect=AssertionError('No journal write on rejection'))
                with patch('infra.release.controller.github',return_value=run),self.assertRaises(ReleaseError):
                    c.reconcile_publication(CONTROLLER,99)
                c.checkpoint.assert_not_called();c.command.assert_not_called()

    def test_lost_checkpoint_response_is_reconciled_without_repeating_mutations(self):
        with tempfile.TemporaryDirectory() as d:
            c=self.controller(d);checkpoint=c.checkpoint
            def lost():checkpoint();raise TimeoutError()
            c.checkpoint=lost
            with patch('infra.release.controller.github',return_value={'status':'completed','head_sha':REVISION}):
                with self.assertRaises(TimeoutError):c.reconcile_publication(CONTROLLER,99)
                c.state,c.etag=c.store.journal(REVISION)
                c.checkpoint=Mock(side_effect=AssertionError('Must not rewrite'))
                c.reconcile_publication(CONTROLLER,99)
                c.checkpoint.assert_not_called()

    def test_stale_journal_etag_does_not_overwrite_concurrent_state(self):
        with tempfile.TemporaryDirectory() as d:
            c=self.controller(d)
            c.store.record(REVISION,{'revision':REVISION,'phase':'prepared','operations':{}},c.etag)
            with patch('infra.release.controller.github',return_value={'status':'completed','head_sha':REVISION}):
                with self.assertRaisesRegex(ReleaseError,'JOURNAL_CONFLICT'):c.reconcile_publication(CONTROLLER,99)
            self.assertEqual('prepared',c.store.journal(REVISION)[0]['phase'])

    def test_recovery_entrypoint_checks_both_main_ci_identities_before_aws(self):
        with patch('infra.release.recover_publication.git') as git,patch('infra.release.recover_publication.resolve') as resolve,patch('infra.release.recover_publication.Controller') as constructor:
            git.side_effect=[CONTROLLER,'',REVISION]
            recover(REVISION,42,CONTROLLER,99,'synthetic')
            self.assertEqual([(CONTROLLER,99,'synthetic'),(REVISION,42,'synthetic')],
                [call.args for call in resolve.call_args_list])
            constructor.return_value.reconcile_publication.assert_called_once_with(CONTROLLER,99)

    def test_uncommitted_controller_failed_ci_and_divergence_stop_before_aws(self):
        for bad in ('head','dirty','ci','ancestry'):
            with self.subTest(bad=bad),patch('infra.release.recover_publication.git') as git,patch('infra.release.recover_publication.resolve') as resolve,patch('infra.release.recover_publication.Controller') as constructor:
                git.side_effect=[('b'*40 if bad=='head' else CONTROLLER),(' M infra/release/controller.py' if bad=='dirty' else ''),('b'*40 if bad=='ancestry' else REVISION)]
                if bad=='ci':resolve.side_effect=ReleaseError('CI_NOT_SUCCESSFUL')
                with self.assertRaises(ReleaseError):recover(REVISION,42,CONTROLLER,99,'synthetic')
                constructor.assert_not_called()


class RecoveryCheckoutTest(unittest.TestCase):
    def git(self,*args):
        return subprocess.check_output(['git',*args],stderr=subprocess.STDOUT,text=True).strip()

    def commit(self):
        self.git('-c','user.name=Synthetic fixture','-c','user.email=fixture@example.test',
                 'commit','-qm','Synthetic recovery checkout')
        return self.git('rev-parse','HEAD')

    def test_real_git_allows_import_bytecode_but_rejects_modified_and_extra_files(self):
        original=os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory);self.git('init','-q')
                source=Path('infra/release/controller.py');source.parent.mkdir(parents=True)
                source.write_text('fixture_value = 1\n')
                self.git('add','--',str(source));head=self.commit()
                # Explicit compilation creates real cache bytecode even when the
                # surrounding test runner disables implicit bytecode writes.
                py_compile.compile(str(source),doraise=True)
                self.assertTrue(list(source.parent.glob('__pycache__/*.pyc')))
                with patch('infra.release.recover_publication.resolve'),patch('infra.release.recover_publication.Controller') as constructor:
                    recover(head,42,head,99,'synthetic')
                    constructor.assert_called_once()
                dirty_paths=[source,Path('infra/release/extra.py'),
                    Path('infra/release/__pycache__/extra.py'),Path('infra/release/notes.txt'),
                    Path('infra/release/outside_cache.pyc')]
                for path in dirty_paths:
                    with self.subTest(path=str(path)):
                        prior=path.read_bytes() if path.exists() else None
                        path.write_text('unexpected change\n')
                        try:
                            with patch('infra.release.recover_publication.resolve') as resolve,patch('infra.release.recover_publication.Controller') as constructor:
                                with self.assertRaisesRegex(ReleaseError,'RECOVERY_CONTROLLER_NOT_COMMITTED'):
                                    recover(head,42,head,99,'synthetic')
                                resolve.assert_not_called();constructor.assert_not_called()
                        finally:
                            if prior is None:path.unlink()
                            else:path.write_bytes(prior)
            finally:os.chdir(original)

    def test_real_git_does_not_ignore_modifications_to_tracked_cache_bytecode(self):
        original=os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory);self.git('init','-q')
                cached=Path('infra/release/__pycache__/tracked.pyc');cached.parent.mkdir(parents=True)
                cached.write_bytes(b'synthetic tracked cache')
                self.git('add','--',str(cached));head=self.commit()
                cached.write_bytes(b'changed tracked cache')
                with patch('infra.release.recover_publication.resolve') as resolve,patch('infra.release.recover_publication.Controller') as constructor:
                    with self.assertRaisesRegex(ReleaseError,'RECOVERY_CONTROLLER_NOT_COMMITTED'):
                        recover(head,42,head,99,'synthetic')
                    resolve.assert_not_called();constructor.assert_not_called()
            finally:os.chdir(original)
