module sync_fifo #(
    parameter WIDTH = 16,
    parameter DEPTH = 16
) (
    input  wire                   clk,
    input  wire                   rst,
    input  wire                   wr_en,
    input  wire [WIDTH-1:0]       wr_data,
    input  wire                   rd_en,
    output reg  [WIDTH-1:0]       rd_data,
    output reg                    rd_valid,
    output wire                   full,
    output wire                   empty,
    output wire [$clog2(DEPTH):0] count
);

    localparam ADDR_W = (DEPTH > 1) ? $clog2(DEPTH) : 1;

    reg [WIDTH-1:0]       mem [0:DEPTH-1];
    reg [ADDR_W-1:0]      wr_ptr;
    reg [ADDR_W-1:0]      rd_ptr;
    reg [$clog2(DEPTH):0] cnt;

    wire do_rd = rd_en && !empty;
    wire do_wr = wr_en && (!full || do_rd);

    assign empty = (cnt == 0);
    assign full  = (cnt == DEPTH);
    assign count = cnt;

    always @(posedge clk) begin
        if (rst) begin
            wr_ptr   <= {ADDR_W{1'b0}};
            rd_ptr   <= {ADDR_W{1'b0}};
            cnt      <= {($clog2(DEPTH)+1){1'b0}};
            rd_data  <= {WIDTH{1'b0}};
            rd_valid <= 1'b0;
        end else begin
            if (do_rd) begin
                rd_data  <= mem[rd_ptr];
                rd_valid <= 1'b1;
                if (rd_ptr == DEPTH - 1)
                    rd_ptr <= {ADDR_W{1'b0}};
                else
                    rd_ptr <= rd_ptr + 1'b1;
            end else begin
                rd_valid <= 1'b0;
            end

            if (do_wr) begin
                mem[wr_ptr] <= wr_data;
                if (wr_ptr == DEPTH - 1)
                    wr_ptr <= {ADDR_W{1'b0}};
                else
                    wr_ptr <= wr_ptr + 1'b1;
            end

            if (do_wr && !do_rd)
                cnt <= cnt + 1'b1;
            else if (!do_wr && do_rd)
                cnt <= cnt - 1'b1;
        end
    end

endmodule
