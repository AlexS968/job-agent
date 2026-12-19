"""Conservative source-level D2 guard before an ordinary PR may merge.

The saved Terraform plan remains the authoritative provider-level check.
"""
import re
from .core import digest, encoded, require, ReleaseError, PLAN_ALLOWED_TYPES

RESOURCE = re.compile(r'^resource[ \t]+"([^"]+)"[ \t]+"([^"]+)"[ \t]*\{', re.MULTILINE)
BLOCK_END = re.compile(r'^\}', re.MULTILINE)
POLICY_TYPES = ('aws_iam_', 'aws_s3_bucket_policy', 'aws_sqs_queue_policy', 'aws_security_group')

STATIC_READER_ADOPTION = '''resource "aws_iam_role_policy" "frontend_release_read" {
  count = var.enable_vacancy_page && var.frontend_release_bucket != "" ? 1 : 0
  name  = "frontend-delivery-bootstrap"
  role  = aws_iam_role.vacancy_page[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = ["arn:aws:s3:::${var.frontend_release_bucket}/release/frontend/pointer.json", "arn:aws:s3:::${var.frontend_release_bucket}/release/frontend/versions/*"]
      },
      {
        Sid      = "ListOnlyRequiredPrefixes"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = "arn:aws:s3:::${var.frontend_release_bucket}"
        Condition = {
          StringLike = {
            "s3:prefix" = ["release/frontend/pointer.json", "release/frontend/versions/*"]
          }
        }
      }
    ]
  })
}'''

STATIC_READER_IMPORT = '''import {
  for_each = var.enable_vacancy_page && var.frontend_release_bucket != "" ? { reader = "${var.name_prefix}-vacancy-reader:frontend-delivery-bootstrap" } : {}
  to       = aws_iam_role_policy.frontend_release_read[0]
  id       = each.value
}'''



def resources(texts):
    found = {}
    for path, text in texts.items():
        for match in RESOURCE.finditer(text):
            address = '.'.join(match.groups())
            end = BLOCK_END.search(text, match.end())
            require(end is not None and address not in found, 'TERRAFORM_RESOURCE_DECLARATION_INVALID')
            found[address] = (path, text[match.start():end.end()])
    return found


def authority_scope(before, after):
    old, new = resources(before), resources(after)
    removed = sorted(old.keys() - new.keys())
    added = sorted(new.keys() - old.keys())
    # B1 adopts the exact existing externally installed static-reader policy via Terraform import.
    # This exception grants nothing; the plan guard rejects any provider action on this imported IAM resource.
    adoption = 'aws_iam_role_policy.frontend_release_read'
    if adoption in added:
        block = new[adoption][1]
        source = after[new[adoption][0]]
        require(block == STATIC_READER_ADOPTION and STATIC_READER_IMPORT in source,
                'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED')
        added.remove(adoption)
    require(not removed and not added, 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED')
    for address in old.keys() & new.keys():
        if address.split('.', 1)[0] not in PLAN_ALLOWED_TYPES:
            require(old[address][1] == new[address][1], 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED')
        if address.startswith(POLICY_TYPES):
            require(old[address][1] == new[address][1], 'IAM_AUTHORITY_REVIEW_REQUIRED')
        if address.startswith(('aws_lambda_function.', 'aws_ecs_task_definition.', 'aws_scheduler_schedule.')):
            role_fields = re.compile(r'^\s*(?:role|role_arn|task_role_arn|execution_role_arn)\s*=.*$', re.MULTILINE)
            require(role_fields.findall(old[address][1]) == role_fields.findall(new[address][1]),
                    'IAM_AUTHORITY_REVIEW_REQUIRED')


def verify_authority(base, git, approved=None):
    paths = lambda ref: [name for name in git('ls-tree','-r','--name-only',ref,'infra/terraform').splitlines() if name.endswith('.tf')]
    old={path:git('show',base+':'+path) for path in paths(base)}
    new={path:git('show','HEAD:'+path) for path in paths('HEAD')}
    try:
        authority_scope(old,new)
    except ReleaseError:
        delta = {path: {'before': digest(old[path].encode()) if path in old else None,
                        'after': digest(new[path].encode()) if path in new else None}
                 for path in sorted(old.keys() | new.keys()) if old.get(path) != new.get(path)}
        fingerprint = digest(encoded(delta))
        require(approved == fingerprint, 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED_' + fingerprint)
