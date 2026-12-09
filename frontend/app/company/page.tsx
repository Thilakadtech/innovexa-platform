import { CompanyProfileCard } from "@/components/admin/company-profile"
import { PageHeader } from "@/components/page-header"

export default function CompanyPage() {
  return (
    <div className="max-w-3xl">
      <PageHeader title="About the company" sub="The AI uses this profile to judge how well ideas fit." />
      <CompanyProfileCard />
    </div>
  )
}
