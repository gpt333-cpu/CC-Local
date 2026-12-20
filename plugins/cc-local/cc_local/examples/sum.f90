program serial_sum
  use iso_fortran_env, only: int64
  implicit none
  integer(int64) :: i, total

  total = 0_int64
  do i = 1_int64, 1000000_int64
    total = total + i
  end do
  print '(I0)', total
end program serial_sum
