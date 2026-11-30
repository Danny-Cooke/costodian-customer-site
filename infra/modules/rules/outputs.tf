output "bucket_name" {
  description = "The bucket the rules are published to and read from."
  value       = aws_s3_bucket.rules.id
}

output "bucket_arn" {
  description = "The ARN of the rules bucket."
  value       = aws_s3_bucket.rules.arn
}
