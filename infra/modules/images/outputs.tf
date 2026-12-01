output "repository_urls" {
  description = "Each image's repository, as an image is addressed: registry and repository name."
  value       = { for image, repository in aws_ecr_repository.image : image => repository.repository_url }
}

output "repository_arns" {
  description = "Each image's repository."
  value       = { for image, repository in aws_ecr_repository.image : image => repository.arn }
}
