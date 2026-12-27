# Copy these into GitHub repository variables (see README).
output "TF_STATE_BUCKET" {
  value = aws_s3_bucket.state.bucket
}

output "AWS_PLAN_ROLE_ARN" {
  value = aws_iam_role.plan.arn
}

output "AWS_DEPLOY_ROLE_ARN_DEV" {
  value = aws_iam_role.deploy["dev"].arn
}

output "AWS_DEPLOY_ROLE_ARN_PROD" {
  value = aws_iam_role.deploy["prod"].arn
}
