# GitHub Actions logs in through OIDC, so no AWS keys are stored in GitHub.
#
#   ticket-api-gha-plan         pull requests, read-only
#   ticket-api-gha-deploy-dev   jobs in the GitHub environment "dev"
#   ticket-api-gha-deploy-prod  jobs in the GitHub environment "prod" (needs approval)
#
# A deploy role can create the Lambda role, so it could try to give that role more rights
# than it has itself. The permissions boundary below caps whatever the Lambda role gets.

locals {
  environments = toset(["dev", "prod"])
  arn          = "arn:aws"
  regional     = "${var.region}:${local.account_id}"
  role_arn     = "arn:aws:iam::${local.account_id}:role"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "trust" {
  for_each = {
    plan = "${var.github_subject_prefix}:pull_request"
    dev  = "${var.github_subject_prefix}:environment:dev"
    prod = "${var.github_subject_prefix}:environment:prod"
  }

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = [each.value]
    }
  }
}

# --- Upper limit for the Lambda role -----------------------------------------------------

data "aws_iam_policy_document" "boundary" {
  for_each = local.environments

  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:Query"]
    resources = ["${local.arn}:dynamodb:${local.regional}:table/ticket-api-${each.key}"]
  }

  statement {
    actions   = ["ssm:GetParameter"]
    resources = ["${local.arn}:ssm:${local.regional}:parameter/ticket-api/${each.key}/*"]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${local.arn}:logs:${local.regional}:log-group:/aws/lambda/ticket-api-${each.key}:*"]
  }
}

resource "aws_iam_policy" "boundary" {
  for_each = local.environments

  name   = "ticket-api-boundary-${each.key}"
  policy = data.aws_iam_policy_document.boundary[each.key].json
}

# --- Deploy roles ------------------------------------------------------------------------

data "aws_iam_policy_document" "deploy" {
  for_each = local.environments

  statement {
    sid       = "StateList"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }

  statement {
    sid     = "State"
    actions = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = [
      "${aws_s3_bucket.state.arn}/app/${each.key}.tfstate",
      "${aws_s3_bucket.state.arn}/app/${each.key}.tfstate.tflock",
    ]
  }

  statement {
    sid = "Table"
    actions = [
      "dynamodb:CreateTable",
      "dynamodb:DeleteTable",
      "dynamodb:DescribeContinuousBackups",
      "dynamodb:DescribeTable",
      "dynamodb:DescribeTimeToLive",
      "dynamodb:ListTagsOfResource",
      "dynamodb:TagResource",
      "dynamodb:UntagResource",
      "dynamodb:UpdateContinuousBackups",
      "dynamodb:UpdateTable",
    ]
    resources = ["${local.arn}:dynamodb:${local.regional}:table/ticket-api-${each.key}"]
  }

  statement {
    sid       = "Function"
    actions   = ["lambda:*"]
    resources = ["${local.arn}:lambda:${local.regional}:function:ticket-api-${each.key}"]
  }

  # API Gateway ARNs contain generated IDs, so they cannot be limited by name.
  statement {
    sid     = "ApiGateway"
    actions = ["apigateway:DELETE", "apigateway:GET", "apigateway:PATCH", "apigateway:POST", "apigateway:PUT", "apigateway:TagResource"]
    resources = [
      "${local.arn}:apigateway:${var.region}::/apis",
      "${local.arn}:apigateway:${var.region}::/apis/*",
      "${local.arn}:apigateway:${var.region}::/tags/*",
    ]
  }

  statement {
    sid = "LogGroup"
    actions = [
      "logs:CreateLogGroup",
      "logs:DeleteLogGroup",
      "logs:ListTagsForResource",
      "logs:PutRetentionPolicy",
      "logs:TagResource",
      "logs:UntagResource",
    ]
    resources = [
      "${local.arn}:logs:${local.regional}:log-group:/aws/lambda/ticket-api-${each.key}",
      "${local.arn}:logs:${local.regional}:log-group:/aws/lambda/ticket-api-${each.key}:*",
    ]
  }

  # These list calls do not support resource-level permissions.
  statement {
    sid       = "Describe"
    actions   = ["logs:DescribeLogGroups", "ssm:DescribeParameters"]
    resources = ["*"]
  }

  statement {
    sid = "Parameter"
    actions = [
      "ssm:AddTagsToResource",
      "ssm:DeleteParameter",
      "ssm:GetParameter",
      "ssm:GetParameters",
      "ssm:ListTagsForResource",
      "ssm:PutParameter",
      "ssm:RemoveTagsFromResource",
    ]
    resources = ["${local.arn}:ssm:${local.regional}:parameter/ticket-api/${each.key}/*"]
  }

  statement {
    sid       = "LambdaRoleWithBoundary"
    actions   = ["iam:CreateRole", "iam:DeleteRolePolicy", "iam:PutRolePermissionsBoundary", "iam:PutRolePolicy"]
    resources = ["${local.role_arn}/ticket-api-app-${each.key}"]

    condition {
      test     = "StringEquals"
      variable = "iam:PermissionsBoundary"
      values   = [aws_iam_policy.boundary[each.key].arn]
    }
  }

  statement {
    sid = "LambdaRole"
    actions = [
      "iam:DeleteRole",
      "iam:GetRole",
      "iam:GetRolePolicy",
      "iam:ListAttachedRolePolicies",
      "iam:ListInstanceProfilesForRole",
      "iam:ListRolePolicies",
      "iam:TagRole",
      "iam:UntagRole",
      "iam:UpdateAssumeRolePolicy",
    ]
    resources = ["${local.role_arn}/ticket-api-app-${each.key}"]
  }

  statement {
    sid       = "PassLambdaRole"
    actions   = ["iam:PassRole"]
    resources = ["${local.role_arn}/ticket-api-app-${each.key}"]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "deploy" {
  for_each = local.environments

  name               = "ticket-api-gha-deploy-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.trust[each.key].json
}

resource "aws_iam_role_policy" "deploy" {
  for_each = local.environments

  name   = "deploy"
  role   = aws_iam_role.deploy[each.key].id
  policy = data.aws_iam_policy_document.deploy[each.key].json
}

# --- Plan role (pull requests) -----------------------------------------------------------

data "aws_iam_policy_document" "plan" {
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }

  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.state.arn}/app/*"]
  }

  statement {
    actions = [
      "dynamodb:DescribeContinuousBackups",
      "dynamodb:DescribeTable",
      "dynamodb:DescribeTimeToLive",
      "dynamodb:ListTagsOfResource",
    ]
    resources = ["${local.arn}:dynamodb:${local.regional}:table/ticket-api-*"]
  }

  statement {
    actions   = ["lambda:GetFunction", "lambda:GetFunctionCodeSigningConfig", "lambda:GetPolicy", "lambda:ListVersionsByFunction"]
    resources = ["${local.arn}:lambda:${local.regional}:function:ticket-api-*"]
  }

  statement {
    actions   = ["apigateway:GET"]
    resources = ["${local.arn}:apigateway:${var.region}::/apis*"]
  }

  statement {
    actions   = ["logs:DescribeLogGroups", "ssm:DescribeParameters"]
    resources = ["*"]
  }

  statement {
    actions   = ["logs:ListTagsForResource"]
    resources = ["${local.arn}:logs:${local.regional}:log-group:/aws/lambda/ticket-api-*"]
  }

  statement {
    actions   = ["ssm:GetParameter", "ssm:ListTagsForResource"]
    resources = ["${local.arn}:ssm:${local.regional}:parameter/ticket-api/*"]
  }

  statement {
    actions   = ["iam:GetRole", "iam:GetRolePolicy", "iam:ListAttachedRolePolicies", "iam:ListRolePolicies"]
    resources = ["${local.role_arn}/ticket-api-app-*"]
  }
}

resource "aws_iam_role" "plan" {
  name               = "ticket-api-gha-plan"
  assume_role_policy = data.aws_iam_policy_document.trust["plan"].json
}

resource "aws_iam_role_policy" "plan" {
  name   = "plan"
  role   = aws_iam_role.plan.id
  policy = data.aws_iam_policy_document.plan.json
}
