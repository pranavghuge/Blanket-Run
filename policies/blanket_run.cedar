// Blanket Run authorization policies. Cedar is default-deny: an action not permitted below is denied.
// Evaluated in the backend request path by backend/authz.py (cedarpy -> Cedar engine).

// ---------------------------------------------------------------- explicit denials
// Defence in depth. Forbid rules use no attribute access, so they cannot error out and be skipped.
@id("forbid-privileged-actions-unless-coordinator")
forbid (
  principal,
  action in [Action::"createPoint", Action::"createShelter", Action::"evaluateRequest", Action::"allocate",
             Action::"dissolve", Action::"resolveException", Action::"proposals"],
  resource
) unless { principal is Coordinator };

@id("forbid-volunteer-stock-and-request-changes")
forbid (
  principal is Volunteer,
  action in [Action::"receive", Action::"quarantine", Action::"adjust", Action::"createRequest",
             Action::"editRequest"],
  resource
);

// ---------------------------------------------------------------- Coordinator
// Listed action by action: no wildcard. A coordinator cannot claim (claiming is for volunteers).
@id("coordinator-platform-actions")
permit (
  principal is Coordinator,
  action in [Action::"createPoint", Action::"createShelter", Action::"evaluateRequest", Action::"allocate",
             Action::"dissolve", Action::"resolveException", Action::"proposals", Action::"exceptions",
             Action::"conservation", Action::"trace", Action::"directory", Action::"openBundles",
             Action::"myRun"],
  resource is Platform
);

@id("coordinator-stock-and-requests")
permit (
  principal is Coordinator,
  action in [Action::"receive", Action::"stock", Action::"quarantine", Action::"adjust",
             Action::"createRequest", Action::"shelterView", Action::"requestHistory", Action::"editRequest"],
  resource
);

@id("coordinator-bundle-operations")
permit (
  principal is Coordinator,
  action in [Action::"release", Action::"confirmPickup", Action::"cannotContinue", Action::"confirmDelivery",
             Action::"bundle"],
  resource is Bundle
);

// ---------------------------------------------------------------- Volunteer
@id("volunteer-browse")
permit (
  principal is Volunteer,
  action in [Action::"directory", Action::"openBundles", Action::"myRun"],
  resource is Platform
);

@id("volunteer-view-and-claim-bundle")
permit (
  principal is Volunteer,
  action in [Action::"claim", Action::"bundle"],
  resource is Bundle
);

// Release: only the current holder. A volunteer who held it earlier may still ask once it is unheld,
// so a repeated release gets the application's ALREADY_RELEASED conflict instead of a denial.
@id("volunteer-release-own-claim")
permit (
  principal is Volunteer,
  action == Action::"release",
  resource is Bundle
) when { resource has holder && resource.holder == principal };

@id("volunteer-release-already-released")
permit (
  principal is Volunteer,
  action == Action::"release",
  resource is Bundle
) when { !(resource has holder) && resource.claimants.contains(principal) };

// Pickup: the holder, or someone who held it earlier (the application answers TAKEN_OVER without changing anything).
@id("volunteer-pickup-own-or-former-claim")
permit (
  principal is Volunteer,
  action == Action::"confirmPickup",
  resource is Bundle
) when { resource.claimants.contains(principal) };

@id("volunteer-handoff-own-claim")
permit (
  principal is Volunteer,
  action in [Action::"cannotContinue", Action::"confirmDelivery"],
  resource is Bundle
) when { resource has holder && resource.holder == principal };

// ---------------------------------------------------------------- Collection point staff
@id("point-staff-browse")
permit (
  principal is PointStaff,
  action in [Action::"exceptions", Action::"conservation", Action::"trace", Action::"directory",
             Action::"openBundles"],
  resource is Platform
);

@id("point-staff-own-point")
permit (
  principal is PointStaff,
  action in [Action::"receive", Action::"stock"],
  resource is Point
) when { resource == principal.point };

@id("point-staff-own-lots")
permit (
  principal is PointStaff,
  action in [Action::"quarantine", Action::"adjust"],
  resource is Lot
) when { resource has point && resource.point == principal.point };

@id("point-staff-pickup-at-own-point")
permit (
  principal is PointStaff,
  action == Action::"confirmPickup",
  resource is Bundle
) when { resource has point && resource.point == principal.point };

@id("point-staff-view-bundle-at-own-point")
permit (
  principal is PointStaff,
  action == Action::"bundle",
  resource is Bundle
) when { resource has point && resource.point == principal.point };

// ---------------------------------------------------------------- Shelter staff
@id("shelter-staff-browse")
permit (
  principal is ShelterStaff,
  action in [Action::"directory", Action::"openBundles"],
  resource is Platform
);

@id("shelter-staff-own-shelter")
permit (
  principal is ShelterStaff,
  action in [Action::"createRequest", Action::"shelterView", Action::"requestHistory"],
  resource is Shelter
) when { resource == principal.shelter };

@id("shelter-staff-own-request")
permit (
  principal is ShelterStaff,
  action == Action::"editRequest",
  resource is Request
) when { resource has shelter && resource.shelter == principal.shelter };

@id("shelter-staff-own-deliveries")
permit (
  principal is ShelterStaff,
  action == Action::"confirmDelivery",
  resource is Bundle
) when { resource has shelter && resource.shelter == principal.shelter };

@id("shelter-staff-view-own-bundle")
permit (
  principal is ShelterStaff,
  action == Action::"bundle",
  resource is Bundle
) when { resource has shelter && resource.shelter == principal.shelter };
