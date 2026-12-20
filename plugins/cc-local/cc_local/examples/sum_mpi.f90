program distributed_sum
  use mpi_f08
  use iso_fortran_env, only: int64
  implicit none
  integer :: rank, ranks
  integer(int64) :: i, partial, total

  call MPI_Init()
  call MPI_Comm_rank(MPI_COMM_WORLD, rank)
  call MPI_Comm_size(MPI_COMM_WORLD, ranks)

  ! Cyclic partitioning also covers non-divisible sizes, such as three ranks.
  partial = 0_int64
  do i = rank + 1, 1000000_int64, ranks
    partial = partial + i
  end do
  call MPI_Reduce(partial, total, 1, MPI_INTEGER8, MPI_SUM, 0, MPI_COMM_WORLD)
  if (rank == 0) print '(I0)', total
  call MPI_Finalize()
end program distributed_sum
