# The pipeline's footing in dev: non-secret configuration, committed. The
# shared naming values, and the list of services, are in
# ../platform.tfvars.json.
#
# Every action the pipeline may take is written here, in full, once. A service
# role gets its own read_actions and write_actions; the plan role gets every
# service's read_actions and no write action at all, so the two can never drift
# apart. There is no wildcard action anywhere; where a resource cannot be
# scoped, the pattern it names says so in main.tf.
#
# The read sets are deliberately complete rather than minimal: the AWS provider
# reads the whole of a resource on every refresh, and a missing read action
# costs a failed pipeline run.
#
# The Destroy workflow runs as these same roles, not as an administrator, so
# each one can delete and unprotect what it creates as well as create it.

github_owner = "Danny-Cooke"

# Three GitHub environments: a pull request can only reach the read-only plan
# role, only a deploy from main can reach the role that may assume the service
# roles, and only the bootstrap environment - which needs a reviewer's approval
# - can reach the seed's bootstrap role, which is the only role that may change
# this stack.
github_environments = {
  bootstrap = "dev-bootstrap"
  plan      = "dev-plan"
  deploy    = "dev"
}

# ------------------------------------------------------------------- the seed
#
# Read by scripts/seed.sh and given to infra/seed/seed.yaml. Nothing in this
# stack uses them: the seed is CloudFormation, so that it needs no Terraform
# state, and these are declared here so that they are declared once.

# This account had no GitHub sign-in provider when this was written. False
# makes the seed read the existing one instead of creating it; an account can
# hold only one per issuer.
create_oidc_provider = true

# GitHub's published thumbprints for token.actions.githubusercontent.com. IAM
# validates this issuer against its own trust store and ignores them, and the
# resource still takes the list.
github_oidc_thumbprints = [
  "6938fd4d98bab03faadb97b34396831e3780aea1",
  "1c58a3a8518e8759bf075b76b750d4f2df264fcd",
]

# The seed is the one thing not made by Terraform.
seed_managed_by = "cloudformation"

site_state_key      = "site/terraform.tfstate"
bootstrap_state_key = "bootstrap/terraform.tfstate"

# Role chaining, and the session tag the provider sends with it.
deploy_assume_actions = ["sts:AssumeRole", "sts:TagSession"]

iam_service     = "access"
publish_service = "publish"

service_roles = {
  # ------------------------------------------------------------------ storage
  storage = {
    description = "Creates and configures the site bucket, the bucket received mail is kept in, the bucket the rules are published to, the bucket requests for help are kept in and the repositories container images are kept in, and empties them when the site is destroyed. It cannot read a file or fetch an image."
    statements = {
      web_bucket = {
        resources = ["web_bucket", "mail_bucket", "rules_bucket", "support_bucket"]
        # The provider reads every one of these on each refresh of
        # aws_s3_bucket and its configuration resources, whether or not this
        # stack sets them.
        read_actions = [
          "s3:GetAccelerateConfiguration",
          "s3:GetBucketAcl",
          "s3:GetBucketCORS",
          "s3:GetBucketLocation",
          "s3:GetBucketLogging",
          "s3:GetBucketNotification",
          "s3:GetBucketObjectLockConfiguration",
          "s3:GetBucketOwnershipControls",
          "s3:GetBucketPolicy",
          "s3:GetBucketPolicyStatus",
          "s3:GetBucketPublicAccessBlock",
          "s3:GetBucketRequestPayment",
          "s3:GetBucketTagging",
          "s3:GetBucketVersioning",
          "s3:GetBucketWebsite",
          "s3:GetEncryptionConfiguration",
          "s3:GetLifecycleConfiguration",
          "s3:GetReplicationConfiguration",
          "s3:ListBucket",
          "s3:ListBucketVersions",
        ]
        write_actions = [
          "s3:CreateBucket",
          "s3:DeleteBucket",
          "s3:DeleteBucketPolicy",
          "s3:PutBucketOwnershipControls",
          "s3:PutBucketPolicy",
          "s3:PutBucketPublicAccessBlock",
          "s3:PutBucketTagging",
          "s3:PutBucketVersioning",
          "s3:PutEncryptionConfiguration",
          "s3:PutLifecycleConfiguration",
        ]
      }
      # Nothing but deletes, and only to empty the bucket on a destroy, which
      # Terraform does itself when web_bucket_force_destroy is set. It cannot
      # read or write a site file: that is the publish role's work.
      web_bucket_objects = {
        resources    = ["web_bucket_objects", "mail_bucket_objects", "rules_bucket_objects", "support_bucket_objects"]
        read_actions = []
        write_actions = [
          "s3:DeleteObject",
          "s3:DeleteObjectVersion",
        ]
      }
      # The repositories the container images are kept in: made, configured
      # and told who may pull. It cannot push an image or fetch one; removing
      # images is only to empty a repository on a destroy.
      images_repositories = {
        resources = ["images_repositories"]
        read_actions = [
          "ecr:DescribeRepositories",
          "ecr:GetLifecyclePolicy",
          "ecr:GetRepositoryPolicy",
          "ecr:ListTagsForResource",
        ]
        write_actions = [
          "ecr:BatchDeleteImage",
          "ecr:CreateRepository",
          "ecr:DeleteLifecyclePolicy",
          "ecr:DeleteRepository",
          "ecr:DeleteRepositoryPolicy",
          "ecr:PutImageScanningConfiguration",
          "ecr:PutImageTagMutability",
          "ecr:PutLifecyclePolicy",
          "ecr:SetRepositoryPolicy",
          "ecr:TagResource",
          "ecr:UntagResource",
        ]
      }
    }
  }

  # --------------------------------------------------------------------- keys
  keys = {
    description = "Creates the KMS keys and their aliases: the sign-up component's, each customer's, the one for received mail and the one for requests for help."
    statements = {
      # Every key in the account and Region: the sign-up component's and every
      # customer's. A key id is generated, so no key can be named, and each
      # key's own policy allows its use through DynamoDB only.
      any_key = {
        resources = ["any_key"]
        read_actions = [
          "kms:DescribeKey",
          "kms:GetKeyPolicy",
          "kms:GetKeyRotationStatus",
          "kms:ListResourceTags",
        ]
        write_actions = [
          "kms:CancelKeyDeletion",
          "kms:CreateAlias",
          "kms:DeleteAlias",
          "kms:DisableKey",
          "kms:DisableKeyRotation",
          "kms:EnableKey",
          "kms:EnableKeyRotation",
          "kms:PutKeyPolicy",
          "kms:ScheduleKeyDeletion",
          "kms:TagResource",
          "kms:UntagResource",
          "kms:UpdateAlias",
          "kms:UpdateKeyDescription",
        ]
      }
      # The sign-up component's alias and every customer's. An alias can be
      # named, so it is, and the same three calls serve both.
      aliases = {
        resources     = ["account_alias", "customer_alias", "mail_alias", "support_alias"]
        read_actions  = []
        write_actions = ["kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias"]
      }
      # CreateKey takes no resource, and the tags it is created with are
      # checked as kms:TagResource on a key that does not exist yet.
      # ListAliases takes no resource either.
      new_keys = {
        resources     = ["unscopable"]
        read_actions  = ["kms:ListAliases"]
        write_actions = ["kms:CreateKey", "kms:TagResource"]
      }
    }
  }

  # --------------------------------------------------------------------- edge
  edge = {
    description = "Creates the distribution, its function and policies, and the web ACL in the edge Region."
    statements = {
      cloudfront_functions = {
        resources = ["cloudfront_functions"]
        read_actions = [
          "cloudfront:DescribeFunction",
          "cloudfront:GetFunction",
        ]
        write_actions = [
          "cloudfront:CreateFunction",
          "cloudfront:DeleteFunction",
          "cloudfront:PublishFunction",
          "cloudfront:TestFunction",
          "cloudfront:UpdateFunction",
        ]
      }
      cloudfront_resources = {
        resources = ["cloudfront_unnamed"]
        read_actions = [
          "cloudfront:GetCachePolicy",
          "cloudfront:GetCachePolicyConfig",
          "cloudfront:GetDistribution",
          "cloudfront:GetDistributionConfig",
          "cloudfront:GetOriginAccessControl",
          "cloudfront:GetOriginAccessControlConfig",
          "cloudfront:GetOriginRequestPolicy",
          "cloudfront:GetOriginRequestPolicyConfig",
          "cloudfront:GetResponseHeadersPolicy",
          "cloudfront:GetResponseHeadersPolicyConfig",
          "cloudfront:ListTagsForResource",
        ]
        write_actions = [
          "cloudfront:CreateDistribution",
          "cloudfront:CreateDistributionWithTags",
          "cloudfront:CreateOriginAccessControl",
          "cloudfront:CreateResponseHeadersPolicy",
          "cloudfront:DeleteDistribution",
          "cloudfront:DeleteOriginAccessControl",
          "cloudfront:DeleteResponseHeadersPolicy",
          "cloudfront:TagResource",
          "cloudfront:UntagResource",
          "cloudfront:UpdateDistribution",
          "cloudfront:UpdateOriginAccessControl",
          "cloudfront:UpdateResponseHeadersPolicy",
        ]
      }
      # CloudFront's list calls and WAF's take no resource.
      cloudfront_listing = {
        resources = ["unscopable"]
        read_actions = [
          "cloudfront:ListCachePolicies",
          "cloudfront:ListDistributions",
          "cloudfront:ListFunctions",
          "cloudfront:ListOriginAccessControls",
          "cloudfront:ListOriginRequestPolicies",
          "cloudfront:ListResponseHeadersPolicies",
        ]
        write_actions = []
      }
      web_acl = {
        resources = ["web_acl"]
        read_actions = [
          "wafv2:GetWebACL",
          "wafv2:GetWebACLForResource",
          "wafv2:ListTagsForResource",
        ]
        write_actions = [
          "wafv2:AssociateWebACL",
          "wafv2:CreateWebACL",
          "wafv2:DeleteWebACL",
          "wafv2:DisassociateWebACL",
          "wafv2:TagResource",
          "wafv2:UntagResource",
          "wafv2:UpdateWebACL",
        ]
      }
      # Naming a managed rule group in a web ACL needs permission on the group,
      # which is AWS's resource and cannot be narrowed further.
      waf_managed_rule_groups = {
        resources     = ["waf_managed_rule_groups"]
        read_actions  = []
        write_actions = ["wafv2:CreateWebACL", "wafv2:UpdateWebACL"]
      }
      # CloudFront checks that whoever puts a certificate on a distribution can
      # see it. The certificate is made by the certificates role.
      distribution_certificate = {
        resources     = ["certificates"]
        read_actions  = ["acm:DescribeCertificate", "acm:GetCertificate"]
        write_actions = []
      }
      # Whether a domain name is already on another distribution. A list call.
      alias_listing = {
        resources     = ["unscopable"]
        read_actions  = ["acm:ListCertificates", "cloudfront:ListConflictingAliases"]
        write_actions = []
      }
      waf_listing = {
        resources = ["unscopable"]
        read_actions = [
          "wafv2:DescribeManagedRuleGroup",
          "wafv2:ListAvailableManagedRuleGroups",
          "wafv2:ListWebACLs",
        ]
        write_actions = []
      }
    }
  }

  # ------------------------------------------------------------- certificates
  certificates = {
    description = "Requests and removes the site's certificate in the edge Region."
    statements = {
      certificates = {
        resources = ["certificates"]
        read_actions = [
          "acm:DescribeCertificate",
          "acm:GetCertificate",
          "acm:ListTagsForCertificate",
        ]
        write_actions = [
          "acm:AddTagsToCertificate",
          "acm:DeleteCertificate",
          "acm:RemoveTagsFromCertificate",
          "acm:RenewCertificate",
          "acm:UpdateCertificateOptions",
        ]
      }
      # RequestCertificate takes no resource: the certificate's id does not
      # exist yet, and the tags it is requested with are checked the same way.
      new_certificates = {
        resources     = ["unscopable"]
        read_actions  = ["acm:ListCertificates"]
        write_actions = ["acm:AddTagsToCertificate", "acm:RequestCertificate"]
      }
    }
  }

  # ---------------------------------------------------------------------- dns
  dns = {
    description = "Writes records in the site's own hosted zone: the site's addresses, the certificate's proof of ownership and the sending identity's."
    statements = {
      zone = {
        resources = ["dns_zone"]
        read_actions = [
          "route53:GetHostedZone",
          "route53:ListResourceRecordSets",
          "route53:ListTagsForResource",
        ]
        write_actions = ["route53:ChangeResourceRecordSets"]
      }
      changes = {
        resources     = ["dns_changes"]
        read_actions  = ["route53:GetChange"]
        write_actions = []
      }
      zone_listing = {
        resources = ["unscopable"]
        read_actions = [
          "route53:ListHostedZones",
          "route53:ListHostedZonesByName",
        ]
        write_actions = []
      }
    }
  }

  # -------------------------------------------------------------------- email
  email = {
    description = "Creates the domain's sending identity in SES, its signing and return-path settings, its configuration set, and the rules for mail the domain receives. It cannot send or read an email."
    statements = {
      identity = {
        resources = ["email_identity"]
        read_actions = [
          "ses:GetEmailIdentity",
          "ses:GetEmailIdentityPolicies",
          "ses:ListTagsForResource",
        ]
        write_actions = [
          "ses:CreateEmailIdentity",
          "ses:CreateEmailIdentityPolicy",
          "ses:DeleteEmailIdentity",
          "ses:DeleteEmailIdentityPolicy",
          "ses:PutEmailIdentityConfigurationSetAttributes",
          "ses:PutEmailIdentityDkimAttributes",
          "ses:PutEmailIdentityDkimSigningAttributes",
          "ses:PutEmailIdentityFeedbackAttributes",
          "ses:PutEmailIdentityMailFromAttributes",
          "ses:TagResource",
          "ses:UntagResource",
          "ses:UpdateEmailIdentityPolicy",
        ]
      }
      configuration_sets = {
        resources = ["email_configuration_sets"]
        read_actions = [
          "ses:GetConfigurationSet",
          "ses:GetConfigurationSetEventDestinations",
          "ses:ListTagsForResource",
        ]
        write_actions = [
          "ses:CreateConfigurationSet",
          "ses:CreateConfigurationSetEventDestination",
          "ses:DeleteConfigurationSet",
          "ses:DeleteConfigurationSetEventDestination",
          "ses:PutConfigurationSetDeliveryOptions",
          "ses:PutConfigurationSetReputationOptions",
          "ses:PutConfigurationSetSendingOptions",
          "ses:PutConfigurationSetSuppressionOptions",
          "ses:TagResource",
          "ses:UntagResource",
          "ses:UpdateConfigurationSetEventDestination",
        ]
      }
      # What happens to mail the domain receives. A receipt rule and its rule
      # set cannot be named in a policy: SES accepts no resource for them.
      receiving = {
        resources = ["unscopable"]
        read_actions = [
          "ses:DescribeActiveReceiptRuleSet",
          "ses:DescribeReceiptRule",
          "ses:DescribeReceiptRuleSet",
          "ses:ListReceiptRuleSets",
        ]
        write_actions = [
          "ses:CreateReceiptRule",
          "ses:CreateReceiptRuleSet",
          "ses:DeleteReceiptRule",
          "ses:DeleteReceiptRuleSet",
          "ses:SetActiveReceiptRuleSet",
          "ses:SetReceiptRulePosition",
          "ses:UpdateReceiptRule",
        ]
      }
      # The account's sending status and the list calls take no resource.
      email_listing = {
        resources = ["unscopable"]
        read_actions = [
          "ses:GetAccount",
          "ses:ListConfigurationSets",
          "ses:ListEmailIdentities",
        ]
        write_actions = []
      }
    }
  }

  # ------------------------------------------------------------ notifications
  notifications = {
    description = "Creates the topic that passes received mail on, and who it is passed to."
    statements = {
      mail_topics = {
        resources = ["mail_topics"]
        read_actions = [
          "sns:GetDataProtectionPolicy",
          "sns:GetTopicAttributes",
          "sns:ListSubscriptionsByTopic",
          "sns:ListTagsForResource",
        ]
        write_actions = [
          "sns:CreateTopic",
          "sns:DeleteTopic",
          "sns:SetTopicAttributes",
          "sns:Subscribe",
          "sns:TagResource",
          "sns:UntagResource",
        ]
      }
      # SNS accepts no resource for a call on a subscription.
      subscriptions = {
        resources     = ["unscopable"]
        read_actions  = ["sns:GetSubscriptionAttributes", "sns:ListTopics"]
        write_actions = ["sns:SetSubscriptionAttributes", "sns:Unsubscribe"]
      }
      # A topic encrypted with the mail key: SNS checks that whoever creates it
      # can see the key.
      topic_key = {
        resources     = ["any_key"]
        read_actions  = ["kms:DescribeKey"]
        write_actions = []
      }
    }
  }

  # ----------------------------------------------------------------- identity
  identity = {
    description = "Creates the Cognito user pool and the browser's app client, the operators group and the sign-in of each operator."
    statements = {
      user_pools = {
        resources = ["user_pools"]
        read_actions = [
          "cognito-idp:DescribeUserPool",
          "cognito-idp:DescribeUserPoolClient",
          "cognito-idp:GetUserPoolMfaConfig",
          "cognito-idp:ListTagsForResource",
          "cognito-idp:ListUserPoolClients",
        ]
        write_actions = [
          "cognito-idp:CreateUserPoolClient",
          "cognito-idp:DeleteUserPool",
          "cognito-idp:DeleteUserPoolClient",
          "cognito-idp:SetUserPoolMfaConfig",
          "cognito-idp:TagResource",
          "cognito-idp:UntagResource",
          "cognito-idp:AddCustomAttributes",
          "cognito-idp:UpdateUserPool",
          "cognito-idp:UpdateUserPoolClient",
        ]
      }
      # The operators group and who is in it: the people who run the product,
      # who read and answer every firm's requests for help. Nobody can put
      # themselves in it: a sign-in is made an operator here and nowhere else.
      operators = {
        resources = ["user_pools"]
        read_actions = [
          "cognito-idp:AdminGetUser",
          "cognito-idp:AdminListGroupsForUser",
          "cognito-idp:GetGroup",
        ]
        write_actions = [
          "cognito-idp:AdminAddUserToGroup",
          "cognito-idp:AdminCreateUser",
          "cognito-idp:AdminDeleteUser",
          "cognito-idp:AdminRemoveUserFromGroup",
          "cognito-idp:AdminUpdateUserAttributes",
          "cognito-idp:CreateGroup",
          "cognito-idp:DeleteGroup",
          "cognito-idp:UpdateGroup",
        ]
      }
      # CreateUserPool takes no resource: the pool's id does not exist yet and
      # carries nothing of its name. The tags it is created with are checked as
      # TagResource on that same non-existent pool.
      new_user_pools = {
        resources     = ["unscopable"]
        read_actions  = ["cognito-idp:ListUserPools"]
        write_actions = ["cognito-idp:CreateUserPool", "cognito-idp:TagResource"]
      }
      # Telling the pool to send through SES: Cognito checks the identity it is
      # given, with the caller's permissions.
      pool_sending_identity = {
        resources = ["email_identity"]
        read_actions = [
          "ses:GetEmailIdentity",
          "ses:GetIdentityVerificationAttributes",
        ]
        write_actions = []
      }
      # The first time, Cognito also makes its own role for sending, with the
      # caller's permissions. That one role, for that one service.
      pool_sending_role = {
        resources     = ["cognito_email_service_role"]
        read_actions  = []
        write_actions = ["iam:CreateServiceLinkedRole"]
        conditions = [
          {
            test     = "StringEquals"
            variable = "iam:AWSServiceName"
            values   = ["email.cognito-idp.amazonaws.com"]
          },
        ]
      }
    }
  }

  # --------------------------------------------------------------------- data
  data = {
    description = "Creates each customer's table and the old shared one, their backups and their encryption."
    statements = {
      # Every customer's table and the one every firm shared before each had its
      # own. The same calls create, protect and delete either, so they are one
      # statement; the Destroy workflow runs as this role, so the deletes are
      # here too.
      tables = {
        resources = ["account_table", "customer_table"]
        read_actions = [
          "dynamodb:DescribeContinuousBackups",
          "dynamodb:DescribeKinesisStreamingDestination",
          "dynamodb:DescribeTable",
          "dynamodb:DescribeTableReplicaAutoScaling",
          "dynamodb:DescribeTimeToLive",
          "dynamodb:ListTagsOfResource",
        ]
        write_actions = [
          "dynamodb:CreateTable",
          "dynamodb:DeleteTable",
          "dynamodb:TagResource",
          "dynamodb:UntagResource",
          "dynamodb:UpdateContinuousBackups",
          "dynamodb:UpdateTable",
          "dynamodb:UpdateTimeToLive",
        ]
      }
      # DynamoDB takes a grant on the key in the caller's name when a table is
      # created with a customer-managed key. The key's own policy allows these
      # only when DynamoDB is the one calling, so this grant adds nothing out
      # of band.
      table_key = {
        resources     = ["any_key"]
        read_actions  = ["kms:DescribeKey"]
        write_actions = ["kms:CreateGrant", "kms:ListGrants", "kms:RevokeGrant"]
      }
      table_listing = {
        resources     = ["unscopable"]
        read_actions  = ["dynamodb:ListTables"]
        write_actions = []
      }
    }
  }

  # --------------------------------------------------------------- parameters
  parameters = {
    description = "Creates one label parameter per customer number and the version catalogue, and reads the pool of labels at plan time."
    statements = {
      # One customer's label and the one version catalogue parameter: the
      # provider reads either with GetParameter and its metadata with
      # DescribeParameters, which takes no resource, and writes either with
      # PutParameter and its tags with the two tag calls.
      labels_and_versions = {
        resources = ["customer_labels", "versions_parameter"]
        read_actions = [
          "ssm:GetParameter",
          "ssm:GetParameters",
          "ssm:ListTagsForResource",
        ]
        write_actions = [
          "ssm:AddTagsToResource",
          "ssm:DeleteParameter",
          "ssm:PutParameter",
          "ssm:RemoveTagsFromResource",
        ]
      }
      # Reading the whole pool is a call on the path itself, and it is a read:
      # the plan role gets it from here, because the data source that sizes the
      # pool runs at plan time.
      customer_label_path = {
        resources     = ["customer_label_path"]
        read_actions  = ["ssm:GetParametersByPath"]
        write_actions = []
      }
      # DescribeParameters is a list call and takes no resource. The provider
      # uses it on every refresh of a parameter, for the description and tier.
      parameter_listing = {
        resources     = ["unscopable"]
        read_actions  = ["ssm:DescribeParameters"]
        write_actions = []
      }
    }
  }

  # ------------------------------------------------------------------ compute
  compute = {
    description = "Creates the functions, the HTTP API, the log groups and the version rule, and may pass the function roles to Lambda and nothing else."
    statements = {
      account_functions = {
        resources = ["account_functions"]
        read_actions = [
          "lambda:GetFunction",
          "lambda:GetFunctionCodeSigningConfig",
          "lambda:GetFunctionConcurrency",
          "lambda:GetFunctionConfiguration",
          "lambda:GetFunctionEventInvokeConfig",
          "lambda:GetFunctionRecursionConfig",
          "lambda:GetFunctionUrlConfig",
          "lambda:GetPolicy",
          "lambda:GetRuntimeManagementConfig",
          "lambda:ListTags",
          "lambda:ListVersionsByFunction",
        ]
        write_actions = [
          "lambda:AddPermission",
          "lambda:CreateFunction",
          "lambda:DeleteFunction",
          "lambda:RemovePermission",
          "lambda:TagResource",
          "lambda:UntagResource",
          "lambda:UpdateFunctionCode",
          "lambda:UpdateFunctionConfiguration",
        ]
      }
      account_log_groups = {
        resources = ["account_log_groups"]
        read_actions = [
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams",
          "logs:ListTagsForResource",
          "logs:ListTagsLogGroup",
        ]
        write_actions = [
          "logs:AssociateKmsKey",
          "logs:CreateLogGroup",
          "logs:DeleteLogGroup",
          "logs:DisassociateKmsKey",
          "logs:PutRetentionPolicy",
          "logs:TagLogGroup",
          "logs:TagResource",
          "logs:UntagLogGroup",
          "logs:UntagResource",
        ]
      }
      # CloudWatch Logs checks that whoever creates an encrypted log group can
      # see the key it names.
      account_key_for_log_groups = {
        resources    = ["any_key"]
        read_actions = []
        write_actions = [
          "kms:DescribeKey",
        ]
      }
      # API Gateway authorises by request path and method, not by API name, and
      # tags are written as a call on /tags. An HTTP API's id is generated, so
      # /apis/* is as narrow as the service allows. GET is the whole read set.
      http_apis = {
        resources     = ["http_apis"]
        read_actions  = ["apigateway:GET"]
        write_actions = ["apigateway:DELETE", "apigateway:PATCH", "apigateway:POST", "apigateway:PUT", "apigateway:TagResource", "apigateway:UntagResource"]
      }
      # Giving the API stage a CloudWatch destination makes a log delivery and
      # a resource policy on the log group. Neither call accepts a resource.
      log_delivery = {
        resources = ["unscopable"]
        read_actions = [
          "logs:DescribeResourcePolicies",
          "logs:GetLogDelivery",
          "logs:ListLogDeliveries",
        ]
        write_actions = [
          "logs:CreateLogDelivery",
          "logs:DeleteLogDelivery",
          "logs:DeleteResourcePolicy",
          "logs:PutResourcePolicy",
          "logs:UpdateLogDelivery",
        ]
      }
      function_listing = {
        resources = ["unscopable"]
        # Listing log groups is granted on the account, never on one group.
        read_actions = [
          "lambda:ListFunctions",
          "logs:DescribeLogGroups",
        ]
        write_actions = []
      }
      # The rule that invokes the catalogue function when a version tag is
      # created. The rule is named, so it is scoped by name; the permission the
      # rule needs on the function is granted by lambda:AddPermission above.
      account_event_rules = {
        resources = ["account_event_rules"]
        read_actions = [
          "events:DescribeRule",
          "events:ListTagsForResource",
          "events:ListTargetsByRule",
        ]
        write_actions = [
          "events:DeleteRule",
          "events:PutRule",
          "events:PutTargets",
          "events:RemoveTargets",
          "events:TagResource",
          "events:UntagResource",
        ]
      }
      # It may hand a function role to Lambda and to nothing else, and only a
      # role of the sign-up component.
      pass_function_roles = {
        resources     = ["account_function_roles"]
        read_actions  = []
        write_actions = ["iam:PassRole"]
        conditions = [
          {
            test     = "StringEquals"
            variable = "iam:PassedToService"
            values   = ["lambda.amazonaws.com"]
          },
        ]
      }
    }
  }

  # ------------------------------------------------------------------- access
  access = {
    description = "Creates the sign-up functions' own roles, the customer data role they assume, and their inline policies, and only with the permissions boundary."
    statements = {
      # A function's role and the customer data role, which is under the
      # customer component's prefix and carries the same boundary.
      function_and_data_roles = {
        resources = ["account_function_roles", "customer_roles"]
        read_actions = [
          "iam:GetRole",
          "iam:GetRolePolicy",
          "iam:ListAttachedRolePolicies",
          "iam:ListInstanceProfilesForRole",
          "iam:ListRolePolicies",
          "iam:ListRoleTags",
        ]
        write_actions = [
          "iam:AttachRolePolicy",
          "iam:CreateRole",
          "iam:DeleteRole",
          "iam:DeleteRolePolicy",
          "iam:DetachRolePolicy",
          "iam:PutRolePermissionsBoundary",
          "iam:PutRolePolicy",
          "iam:TagRole",
          "iam:UntagRole",
          "iam:UpdateAssumeRolePolicy",
          "iam:UpdateRole",
          "iam:UpdateRoleDescription",
        ]
      }
      role_listing = {
        resources     = ["unscopable"]
        read_actions  = ["iam:ListRoles"]
        write_actions = []
      }
    }
  }

  # ------------------------------------------------------------------ publish
  publish = {
    description = "Puts the built site in the bucket and clears the cache, publishes a release of the rules, and pushes a container image. Assumed by the workflow's publish step, never by Terraform."
    statements = {
      web_bucket = {
        resources     = ["web_bucket"]
        read_actions  = ["s3:GetBucketLocation", "s3:ListBucket"]
        write_actions = []
      }
      web_bucket_objects = {
        resources     = ["web_bucket_objects"]
        read_actions  = ["s3:GetObject"]
        write_actions = ["s3:DeleteObject", "s3:PutObject"]
      }
      rules_bucket = {
        resources     = ["rules_bucket"]
        read_actions  = ["s3:GetBucketLocation", "s3:ListBucket"]
        write_actions = []
      }
      # A release is written once and the pointer moved to it. Nothing is
      # deleted: the bucket keeps every version.
      rules_bucket_objects = {
        resources     = ["rules_bucket_objects"]
        read_actions  = ["s3:GetObject"]
        write_actions = ["s3:PutObject"]
      }
      invalidations = {
        resources     = ["cloudfront_distributions"]
        read_actions  = ["cloudfront:GetInvalidation"]
        write_actions = ["cloudfront:CreateInvalidation"]
      }
      # An image is pushed, its scan read, and the approved tag moved to it.
      images_repositories = {
        resources = ["images_repositories"]
        read_actions = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:DescribeImageScanFindings",
          "ecr:DescribeImages",
          "ecr:GetDownloadUrlForLayer",
        ]
        write_actions = [
          "ecr:CompleteLayerUpload",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart",
        ]
      }
      # Signing in to the registry is not an action on any one repository.
      registry_sign_in = {
        resources     = ["unscopable"]
        read_actions  = ["ecr:GetAuthorizationToken"]
        write_actions = []
      }
    }
  }
}

# The IAM role may only create or change a function role while that role
# carries the boundary. iam:PermissionsBoundary is the request's boundary on a
# create, and the target role's boundary on a change.
access_boundary_guarded_actions = [
  "iam:AttachRolePolicy",
  "iam:CreateRole",
  "iam:PutRolePermissionsBoundary",
  "iam:PutRolePolicy",
]

access_never_allowed_actions = ["iam:DeleteRolePermissionsBoundary"]

# Denied on the boundary policy itself and on every pipeline role and policy,
# so the role that writes IAM cannot widen its own ceiling or anyone else's.
access_protected_write_actions = [
  "iam:AttachRolePolicy",
  "iam:CreatePolicy",
  "iam:CreatePolicyVersion",
  "iam:CreateRole",
  "iam:DeletePolicy",
  "iam:DeletePolicyVersion",
  "iam:DeleteRole",
  "iam:DeleteRolePermissionsBoundary",
  "iam:DeleteRolePolicy",
  "iam:DetachRolePolicy",
  "iam:PutRolePermissionsBoundary",
  "iam:PutRolePolicy",
  "iam:SetDefaultPolicyVersion",
  "iam:TagPolicy",
  "iam:TagRole",
  "iam:UntagPolicy",
  "iam:UntagRole",
  "iam:UpdateAssumeRolePolicy",
  "iam:UpdateRole",
  "iam:UpdateRoleDescription",
]

# The ceiling on a sign-up function, and on the customer data role it assumes:
# a customer's table or the old shared one, those tables' keys through DynamoDB,
# its own log stream, the calls that manage a firm's members and which customer
# a person belongs to, taking customer data credentials, and the customer
# labels. Nothing any of those roles is given can exceed it.
function_boundary = {
  dynamodb_actions = [
    "dynamodb:BatchGetItem",
    "dynamodb:BatchWriteItem",
    "dynamodb:DeleteItem",
    "dynamodb:DescribeTable",
    "dynamodb:GetItem",
    "dynamodb:PutItem",
    "dynamodb:Query",
    "dynamodb:UpdateItem",
  ]
  kms_actions = [
    "kms:Decrypt",
    "kms:DescribeKey",
    "kms:GenerateDataKey",
  ]
  logs_actions = [
    "logs:CreateLogStream",
    "logs:PutLogEvents",
  ]
  # Adding a member, removing one, ending a removed member's sessions, reading
  # and setting which customer a person belongs to, and reading which groups
  # one person is in, which is how an operator is told from a customer. Nothing
  # that lists the directory, changes a group or changes the pool's own
  # settings.
  cognito_actions = [
    "cognito-idp:AdminCreateUser",
    "cognito-idp:AdminDeleteUser",
    "cognito-idp:AdminGetUser",
    "cognito-idp:AdminListGroupsForUser",
    "cognito-idp:AdminUpdateUserAttributes",
    "cognito-idp:AdminUserGlobalSignOut",
  ]
  # Taking credentials for one customer's table, and nothing else. A function
  # cannot become anything but the customer data role, and that role cannot
  # become anything at all.
  sts_actions = ["sts:AssumeRole"]
  # One customer's label: read it, write it. Not deleting it: Terraform makes
  # and removes the labels, the API only keeps them up to date.
  ssm_actions = [
    "ssm:GetParameter",
    "ssm:GetParameters",
    "ssm:PutParameter",
  ]
  ssm_path_actions = ["ssm:GetParametersByPath"]
  # Requests for help: read one, write a reply, list them. Not deleting: what
  # was said is kept.
  support_object_actions = ["s3:GetObject", "s3:PutObject"]
  support_bucket_actions = ["s3:ListBucket"]
}
