import { CompanyProfileCard } from "@/components/admin/company-profile"

export default function CompanyPage() {
  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">About the company</h1>
        <p className="text-muted-foreground text-sm">
          Ideas can improve how we work, or grow the business: new products, new revenue, better products for our users and
          better products for our clients. The AI uses this profile to judge fit.
        </p>
      </div>
      <CompanyProfileCard />
    </div>
  )
}
