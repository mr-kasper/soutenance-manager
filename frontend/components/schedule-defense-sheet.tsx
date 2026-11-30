"use client";

import * as React from "react";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { toast } from "sonner";
import { format } from "date-fns";
import { CalendarIcon, Loader2Icon, ChevronDownIcon } from "lucide-react";
import { cn } from "@/lib/utils";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Calendar } from "@/components/ui/calendar";
import { Checkbox } from "@/components/ui/checkbox";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem } from "@/components/ui/command";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { getProfessors, getRooms, Professor, Room, updateDefenseDetails, updateDefenseStatus, assignJuryMember, getJurySuggestions, JurySuggestion } from "@/services/api";
import { acceptAndScheduleDefense, canScheduleDefense, SCHEDULE_BLOCKED_MESSAGE } from "@/lib/defense-workflow";

// Define the enum for JuryRole
const JuryRole = z.enum(["president", "secretary", "examiner", "member"]);

// Define the form schema
const formSchema = z.object({
  defense_date: z.date({
    required_error: "A defense date is required.",
  }),
  defense_time: z.string().min(1, "A defense time is required."),
  room_id: z.number({
    required_error: "A room is required.",
  }),
  jury_members: z.array(z.object({
    professorId: z.number(),
    role: JuryRole,
  })).min(1, "At least one jury member must be selected."),
});

export function ScheduleDefenseSheet({
  defense,
  onDefenseScheduled,
}: {
  defense: any; // Use the schema type later
  onDefenseScheduled: () => void;
}) {
  const form = useForm<z.infer<typeof formSchema>>({
    resolver: zodResolver(formSchema),
    defaultValues: {
      defense_date: defense.defense_date ? new Date(defense.defense_date) : undefined,
      defense_time: defense.defense_time || "",
      room_id: defense.room_id || undefined,
      jury_members: defense.jury_members ? defense.jury_members.map((jm: any) => ({ professorId: jm.professor_id, role: jm.role || 'examiner' })) : [], // Pre-fill if available
    },
  });

  const [professors, setProfessors] = React.useState<Professor[]>([]);
  const [rooms, setRooms] = React.useState<Room[]>([]);
  const [professorsLoading, setProfessorsLoading] = React.useState(true);
  const [professorsError, setProfessorsError] = React.useState<string | null>(null);
  const [isJuryPopoverOpen, setJuryPopoverOpen] = React.useState(false);
  const [jurySuggestions, setJurySuggestions] = React.useState<JurySuggestion[]>([]);
  const [suggestionsLoading, setSuggestionsLoading] = React.useState(true);

  const toggleProfessor = (professorId: number) => {
    const currentSelection = form.getValues("jury_members");
    const existingMember = currentSelection.find(member => member.professorId === professorId);

    if (existingMember) {
      form.setValue("jury_members", currentSelection.filter(member => member.professorId !== professorId), { shouldValidate: true });
    } else {
      form.setValue("jury_members", [...currentSelection, { professorId, role: "examiner" }], { shouldValidate: true });
    }
  };

  React.useEffect(() => {
    async function loadProfessors() {
      try {
        const [fetchedProfessors, fetchedRooms] = await Promise.all([getProfessors(), getRooms()]);
        setProfessors(fetchedProfessors);
        setRooms(fetchedRooms.filter((room) => room.is_active));
      } catch (e: any) {
        setProfessorsError(e.message);
      } finally {
        setProfessorsLoading(false);
      }
    }
    loadProfessors();
  }, []);

  React.useEffect(() => {
    async function loadJurySuggestions() {
      if (!defense?.id) return;
      try {
        const suggestions = await getJurySuggestions(defense.id);
        setJurySuggestions(suggestions);
      } catch (e: any) {
        console.error("Failed to load jury suggestions:", e.message);
      } finally {
        setSuggestionsLoading(false);
      }
    }
    loadJurySuggestions();
  }, [defense?.id]);

  const onSubmit = async (values: z.infer<typeof formSchema>) => {
    toast.info("Accepting request, assigning jury and scheduling...", { id: "schedule-defense" });
    try {
      // accept (pending -> accepted) -> assign jury -> schedule (accepted -> scheduled)
      await acceptAndScheduleDefense(
        defense,
        {
          defense_date: format(values.defense_date, "yyyy-MM-dd"),
          defense_time: values.defense_time,
          room_id: values.room_id,
          jury_members: values.jury_members,
        },
        {
          updateStatus: updateDefenseStatus,
          assignJury: assignJuryMember,
          updateDetails: updateDefenseDetails,
        },
      );

      toast.success("Defense scheduled and jury assigned successfully!", { id: "schedule-defense" });
      onDefenseScheduled(); // Refresh the table
    } catch (error: any) {
      toast.error(error.message || "Failed to schedule defense.", { id: "schedule-defense" });
    }
  };

  const juryMembers = form.watch("jury_members");

  const professorItems = React.useMemo(() => {
    return professors
      .filter((p) => p.user && p.user.id != null)
      .map((professor) => (
        <CommandItem
          key={professor.user.id}
          value={professor.user.id.toString()}
          onSelect={() => toggleProfessor(professor.user.id)}
        >
          <Checkbox
            checked={juryMembers?.some(member => member.professorId === professor.user.id)}
            className="mr-2"
          />
          {`${professor.user.first_name} ${professor.user.last_name}`}
        </CommandItem>
      ));
  }, [professors, juryMembers]);

  if (professorsLoading) {
    return <div>Loading professors...</div>;
  }

  if (professorsError) {
    return <div>Error loading professors: {professorsError}</div>;
  }

  if (!canScheduleDefense(defense.status)) {
    return <p className="py-4 text-sm text-muted-foreground">{SCHEDULE_BLOCKED_MESSAGE}</p>;
  }

  const errors = form.formState.errors;

  return (
    <form onSubmit={form.handleSubmit(onSubmit)} className="flex flex-col gap-5 py-4">
      {/* Date + time side by side on wide screens, stacked on narrow ones */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="defense_date">Date</Label>
          <Popover>
            <PopoverTrigger asChild>
              <Button
                id="defense_date"
                type="button"
                variant={"outline"}
                className={cn(
                  "w-full justify-start text-left font-normal",
                  !form.watch("defense_date") && "text-muted-foreground"
                )}
              >
                <CalendarIcon className="mr-2 h-4 w-4 shrink-0" />
                <span className="truncate">
                  {form.watch("defense_date") ? format(form.watch("defense_date"), "PPP") : "Pick a date"}
                </span>
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="start">
              <Calendar
                mode="single"
                selected={form.watch("defense_date")}
                onSelect={(date) => form.setValue("defense_date", date as Date, { shouldValidate: true })}
                initialFocus
              />
            </PopoverContent>
          </Popover>
          {errors.defense_date && <p className="text-sm text-red-500">{errors.defense_date.message}</p>}
        </div>

        <div className="flex min-w-0 flex-col gap-2">
          <Label htmlFor="defense_time">Time</Label>
          <Input id="defense_time" type="time" className="w-full" {...form.register("defense_time")} />
          {errors.defense_time && <p className="text-sm text-red-500">{errors.defense_time.message}</p>}
        </div>
      </div>

      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor="room_id">Room</Label>
        <Select
          value={form.watch("room_id") ? String(form.watch("room_id")) : undefined}
          onValueChange={(value) => form.setValue("room_id", Number(value), { shouldValidate: true })}
        >
          <SelectTrigger id="room_id" className="w-full">
            <SelectValue placeholder="Select room" />
          </SelectTrigger>
          <SelectContent>
            {rooms.map((room) => (
              <SelectItem key={room.id} value={String(room.id)}>
                {room.name}{room.location ? ` - ${room.location}` : ""}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {errors.room_id && <p className="text-sm text-red-500">{errors.room_id.message}</p>}
      </div>

      {/* AI Jury Suggestions */}
      {!suggestionsLoading && jurySuggestions.length > 0 && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
          <p className="mb-2 text-sm font-semibold text-blue-900">🤖 AI Jury Suggestions</p>
          <div className="space-y-2">
            {jurySuggestions.map((suggestion) => {
              const added = juryMembers?.some(m => m.professorId === suggestion.professor_id);
              return (
                <div key={suggestion.professor_id} className="flex items-start justify-between gap-3 rounded border border-blue-200 bg-white p-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{suggestion.name}</p>
                    <p className="break-words text-xs text-gray-600">{suggestion.reason}</p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="shrink-0"
                    onClick={() => { if (!added) toggleProfessor(suggestion.professor_id); }}
                    disabled={added}
                  >
                    {added ? "Added" : "Add"}
                  </Button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Professor assignment */}
      <div className="flex min-w-0 flex-col gap-2">
        <Label htmlFor="jury_members">Jury Members</Label>
        <Popover open={isJuryPopoverOpen} onOpenChange={setJuryPopoverOpen}>
          <PopoverTrigger asChild>
            <Button id="jury_members" type="button" variant="outline" className="w-full justify-between">
              <span className="truncate">
                {juryMembers.length ? `${juryMembers.length} professor(s) selected` : "Select Professors"}
              </span>
              <ChevronDownIcon className="ml-2 h-4 w-4 shrink-0 opacity-50" />
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-[var(--radix-popover-trigger-width)] min-w-[16rem] p-0" align="start">
            <Command>
              <CommandInput placeholder="Search professors..." />
              <CommandEmpty>No professor found.</CommandEmpty>
              <CommandGroup className="max-h-64 overflow-y-auto">
                {professorItems}
              </CommandGroup>
            </Command>
          </PopoverContent>
        </Popover>
        {errors.jury_members && <p className="text-sm text-red-500">{errors.jury_members.message}</p>}
      </div>

      {juryMembers.length > 0 && (
        <div className="flex flex-col gap-2 rounded-md border p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Jury roles</p>
          {juryMembers.map((member, index) => {
            const professor = professors.find(p => p.user.id === member.professorId);
            const name = professor ? `${professor.user.first_name} ${professor.user.last_name}` : `Professor #${member.professorId}`;
            return (
              <div key={member.professorId} className="grid grid-cols-1 items-center gap-2 sm:grid-cols-[minmax(0,1fr)_10rem]">
                <span className="truncate text-sm" title={name}>{name}</span>
                <Select
                  value={member.role}
                  onValueChange={(value) => {
                    const newJuryMembers = juryMembers.map((m, i) => (i === index ? { ...m, role: value as z.infer<typeof JuryRole> } : m));
                    form.setValue("jury_members", newJuryMembers, { shouldValidate: true });
                  }}
                >
                  <SelectTrigger className="w-full" aria-label={`Role for ${name}`}>
                    <SelectValue placeholder="Select a role" />
                  </SelectTrigger>
                  <SelectContent>
                    {JuryRole.options.map(role => (
                      <SelectItem key={role} value={role}>
                        {role.charAt(0).toUpperCase() + role.slice(1)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            );
          })}
        </div>
      )}

      <Button type="submit" className="w-full" disabled={form.formState.isSubmitting}>
        {form.formState.isSubmitting && (
          <Loader2Icon className="mr-2 h-4 w-4 animate-spin" />
        )}
        Accept &amp; Schedule Defense
      </Button>
    </form>
  );
}
