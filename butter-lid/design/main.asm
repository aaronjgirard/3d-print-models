partdown 2
assembly "Butter crock lid" {
  use lid = part("lid.part")
  use knob = part("knob.part")
  use crock = part("crock.part")
  joint seat = fixed(lid.knob_seat, knob.foot)
  joint on_crock = fixed(lid.jar_seat, crock.rim, same_way: true)
  check no_collisions()
}
